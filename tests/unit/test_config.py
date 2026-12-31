import os
import stat
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from perch import config


class SwapResolverTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config_path = self.root / "perch.toml"
        self.swap_dir = self.root / "llama-swap"
        self.swap_dir.mkdir()
        self._patch_config()

    def _patch_config(self):
        patcher = mock.patch.object(config, "CONFIG_PATH", self.config_path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _write(self, text: str) -> None:
        self.config_path.write_text(text)

    def _touch(self, path: Path) -> Path:
        path.write_text("")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def test_explicit_swap_paths_resolve_against_swap_dir(self):
        self._write(
            f'swap_dir = "{self.swap_dir}"\n'
            'swap_binary = "my-swap"\n'
            'swap_config = "my.yaml"\n'
            'swap_log = "my.log"\n'
        )
        self._touch(self.swap_dir / "my-swap")
        (self.swap_dir / "my.yaml").write_text("")
        paths = config.resolve_swap()
        self.assertEqual(paths.directory, self.swap_dir)
        self.assertEqual(paths.binary, self.swap_dir / "my-swap")
        self.assertEqual(paths.config, self.swap_dir / "my.yaml")
        self.assertEqual(paths.log, self.swap_dir / "my.log")

    def test_missing_swap_dir_auto_discovers_path_binary(self):
        self._write("")
        bindir = self.root / "bin"
        bindir.mkdir()
        self._touch(bindir / "llama-swap")
        (bindir / "config.yaml").write_text("")
        with mock.patch.object(
            config.shutil, "which", return_value=str(bindir / "llama-swap")
        ):
            paths = config.resolve_swap()
        self.assertEqual(paths.directory, bindir)
        self.assertEqual(paths.binary, bindir / "llama-swap")
        self.assertEqual(paths.config, bindir / "config.yaml")

    def test_explicit_missing_swap_dir_does_not_fall_back(self):
        self._write(f'swap_dir = "{self.root / "missing"}"\n')
        with self.assertRaises(config.ConfigError) as raised:
            config.resolve_swap()
        self.assertEqual(raised.exception.key, "swap_dir")

    def test_explicit_missing_binary_does_not_fall_back(self):
        self._write(f'swap_dir = "{self.swap_dir}"\nswap_binary = "missing"\n')
        with self.assertRaises(config.ConfigError) as raised:
            config.resolve_swap()
        self.assertEqual(raised.exception.key, "swap_binary")


class ComfyResolverTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config_path = self.root / "perch.toml"
        self._patch_config()

    def _patch_config(self):
        patcher = mock.patch.object(config, "CONFIG_PATH", self.config_path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _write(self, text: str) -> None:
        self.config_path.write_text(text)

    def _touch(self, path: Path) -> Path:
        path.write_text("")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def test_comfy_launcher_and_cli_are_independent(self):
        launcher = self._touch(self.root / "comfyui")
        cli = self._touch(self.root / "comfy")
        venv = self.root / "venv"
        (venv / "bin").mkdir(parents=True)
        self._touch(venv / "bin" / "comfy")
        self._write(
            f'comfy_launcher = "{launcher}"\n'
            f'comfy_cli = "{cli}"\n'
            f'comfy_venv = "{venv}"\n'
        )
        self.assertEqual(config.comfy_launcher(), launcher)
        self.assertEqual(config.comfy_cli(), cli)
        self.assertEqual(config.comfy_venv(), venv)

    def test_comfy_explicit_missing_launcher_fails_without_fallback(self):
        cli = self._touch(self.root / "comfy")
        self._write(
            f'comfy_launcher = "{self.root / "missing-comfyui"}"\n'
            f'comfy_cli = "{cli}"\n'
        )
        with self.assertRaises(config.ConfigError) as raised:
            config.comfy_launcher()
        self.assertEqual(raised.exception.key, "comfy_launcher")
        self.assertEqual(config.comfy_cli(), cli)

    def test_comfy_venv_derives_from_cli(self):
        venv = self.root / "venv"
        (venv / "bin").mkdir(parents=True)
        cli = self._touch(venv / "bin" / "comfy")
        self._write(f'comfy_cli = "{cli}"\n')
        self.assertEqual(config.comfy_venv(), venv)


class SettingsWriteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config_path = self.root / "perch.toml"
        patcher = mock.patch.object(config, "CONFIG_PATH", self.config_path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _write(self, text: str) -> None:
        self.config_path.write_text(text)

    def test_write_swap_paths_updates_keys_and_preserves_other_lines(self):
        self._write(
            "# machine settings\n"
            'swap_dir = "/old/llama-swap"\n'
            'comfy_launcher = "/comfy/comfyui"\n'
        )
        config.write_swap_paths(
            directory=str(self.root / "new-swap"),
            binary="my-swap",
            config="my.yaml",
            log="my.log",
        )
        text = self.config_path.read_text()
        self.assertIn("# machine settings", text)
        self.assertIn('comfy_launcher = "/comfy/comfyui"', text)
        self.assertIn(f'swap_dir = "{self.root / "new-swap"}"', text)
        self.assertIn('swap_binary = "my-swap"', text)
        self.assertIn('swap_config = "my.yaml"', text)
        self.assertIn('swap_log = "my.log"', text)
        data = tomllib.loads(text)
        self.assertEqual(data["swap_dir"], str(self.root / "new-swap"))
        self.assertEqual(data["comfy_launcher"], "/comfy/comfyui")

    def test_write_swap_paths_removes_empty_optional_keys(self):
        self._write(
            'swap_dir = "/old/llama-swap"\n'
            'swap_binary = "./old-swap"\n'
            'swap_config = "old.yaml"\n'
            'swap_log = "old.log"\n'
        )
        config.write_swap_paths(
            directory=str(self.root / "new-swap"),
        )
        data = tomllib.loads(self.config_path.read_text())
        self.assertEqual(data["swap_dir"], str(self.root / "new-swap"))
        self.assertNotIn("swap_binary", data)
        self.assertNotIn("swap_config", data)
        self.assertNotIn("swap_log", data)

    def test_write_swap_paths_appends_missing_keys(self):
        self._write('swap_dir = "/old/llama-swap"\n')
        config.write_swap_paths(
            directory=str(self.root / "new-swap"),
            binary="new-swap",
            config="new.yaml",
        )
        data = tomllib.loads(self.config_path.read_text())
        self.assertEqual(data["swap_binary"], "new-swap")
        self.assertEqual(data["swap_config"], "new.yaml")
        self.assertNotIn("swap_log", data)

    def test_write_swap_paths_rejects_empty_directory(self):
        with self.assertRaises(ValueError):
            config.write_swap_paths(directory="")


if __name__ == "__main__":
    unittest.main()

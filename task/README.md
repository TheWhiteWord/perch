# task

Working files for the build: the integration plan and its task files. Task
files are ephemeral — when a task completes, its durable outcome folds into
`docs/` and the file is deleted (Doc practice,
`task/integration-plan.md` → Practices).

| File | Stage |
|---|---|
| `integration-plan.md` | The master plan: practices, repo tree, stage order, Stage-0 decisions |
| `T01-contract-panel.md` | 1 — contract + mock + full panel |
| `T02-tray-icon.md` | 1 — SNI tray ring gauge |
| `T03-swap-provider.md` | 2 — SSE provider + parser tests |
| `T04-swap-executor.md` | 2 — swap actions, live |
| `T05-comfy-provider.md` | 3 — comfy polling + freshest gauge |
| `T06-comfy-executor.md` | 3 — lifecycle, cancel, free, live |
| `T07-integration-pass.md` | 4 — full failure-mode matrix, live |
| `T08-packaging-closure.md` | 4 — .desktop/autostart, docs, cleanup |

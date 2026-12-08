"""Entry point: python3 -m perch (from the repo root)."""

import os

# NVIDIA + Wayland: the GL (ngl) renderer resizes a surface one frame
# late — the driver stretches the old buffer into the new geometry,
# visibly on tooltips (GNOME#5832, live-verified here 2026-12-08).
# The Vulkan renderer sizes correctly; user-set values win.
os.environ.setdefault("GSK_RENDERER", "vulkan")

from perch.app import main

if __name__ == "__main__":
    main()

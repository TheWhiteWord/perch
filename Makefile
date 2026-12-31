# perch — user-level install.
#
# No pip, no venv: the app runs on the system Python with the system
# PyGObject (its only runtime dependency). The installed copy is a
# snapshot — run `make install` again after a git pull to update it.
#
# make install    install for the current user: the `perch` command,
#                 the app-grid launcher, the session autostart
#                 observer (started hidden), and the grid icon
# make uninstall  remove every installed file

LIB      ?= $(HOME)/.local/lib
DEST      = $(LIB)/perch
BINDIR    = $(HOME)/.local/bin
APPS      = $(HOME)/.local/share/applications
AUTOSTART = $(HOME)/.config/autostart
ICONS     = $(HOME)/.local/share/icons/hicolor
CONFDIR   = $(HOME)/.config/perch
CONFIG    = $(CONFDIR)/perch.toml

.PHONY: install uninstall demo

# make demo    run the panel from the repo, beside the installed app:
#              its own D-Bus id, no tray icon (closing the window ends
#              it), and intents logged as no-ops — state work can never
#              stop the real services (PERCH_DEMO_LIVE_INTENTS=1 opts
#              into real execution for side-effect tests). The state is
#              re-read every second: edit the file, save, the panel
#              follows. A state captured from the live app
#              (PERCH_SNAPSHOT_DUMP=path perch) drops in as-is — the
#              panel then replays exactly what live saw.
#
#              The state file: with STATE=<path> yours is used
#              untouched; without one, a fresh default is generated
#              from the mock's current code on every launch into the
#              state dir (perch/demo-state.json) — the demo always
#              mirrors the app as it is now, never a committed file to
#              remember updating (that was the drift). Edit the
#              generated one live; keep a state you like as your own
#              file and pass STATE=next time.
#
#              Runs from the repo, never the installed copy — nothing
#              here touches ~/.local/lib/perch. Output is teed to the
#              state dir (perch/demo.log), so the last demo run can be
#              read back without knowing how it was launched; the demo
#              window is marked (amber DEMO pill, "perch — demo" title,
#              no tray) and identifies itself in the log's first line.
#              LD_LIBRARY_PATH is cleared because editor-embedded
#              terminals can inject a libstdc++ old enough to break
#              GTK4 loading.

AUTO_STATE = $${XDG_STATE_HOME:-$$HOME/.local/state}/perch/demo-state.json
DEMO_STATE = $(if $(STATE),$(STATE),$(AUTO_STATE))

demo:
	@mkdir -p "$$(dirname "$(DEMO_STATE)")"
ifeq ($(origin STATE),undefined)
	@env -u LD_LIBRARY_PATH python3 -c "from perch import provider_mock, snapshot_codec; snapshot_codec.write_atomic('$(AUTO_STATE)', provider_mock._state('comfy-batch'))"
	@echo "demo state generated fresh: $(AUTO_STATE)"
endif
	env -u LD_LIBRARY_PATH PERCH_PROVIDER=mock PERCH_MOCK_FILE="$(DEMO_STATE)" \
	python3 -m perch --demo 2>&1 | \
	tee $${XDG_STATE_HOME:-$$HOME/.local/state}/perch/demo.log

install:
	@mkdir -p $(LIB) $(BINDIR) $(APPS) $(AUTOSTART) $(ICONS) $(CONFDIR)
	@rm -rf $(DEST)
	@cp -r perch $(DEST)
	@find $(DEST) -name __pycache__ -type d -exec rm -rf {} +
	@rm -rf $(DEST)/icons/app $(DEST)/icons/preview $(DEST)/icons/tools \
		$(DEST)/icons/tray-ring
	@rm -f $(DEST)/icons/README.md $(DEST)/icons/LICENSE-tabler-icons.txt
	@printf '#!/bin/sh\n# perch — installed launcher (make install)\nPYTHONPATH="$(LIB)" exec env -u LD_LIBRARY_PATH /usr/bin/python3 -m perch "$$@"\n' > $(BINDIR)/perch
	@chmod +x $(BINDIR)/perch
	@cp assets/perch.desktop $(APPS)/
	@cp assets/perch-autostart.desktop $(AUTOSTART)/
	@cp -R perch/icons/app/hicolor/. $(ICONS)/
	@gtk-update-icon-cache -q -t -f $(ICONS) 2>/dev/null || true
	@if [ ! -f $(CONFIG) ]; then cp assets/perch.toml $(CONFIG); echo "config template: $(CONFIG) — edit it for this machine (swap needs swap_dir)"; fi
	@echo "installed: 'perch' command, app-grid launcher, autostart observer (hidden)"

uninstall:
	@rm -rf $(DEST)
	@rm -f $(BINDIR)/perch $(APPS)/perch.desktop $(APPS)/perch-autostart.desktop
	@rm -f $(ICONS)/scalable/apps/perch.svg
	@rm -f $(ICONS)/256x256/apps/perch.png $(ICONS)/128x128/apps/perch.png \
		$(ICONS)/64x64/apps/perch.png $(ICONS)/48x48/apps/perch.png \
		$(ICONS)/32x32/apps/perch.png
	@gtk-update-icon-cache -q -t -f $(ICONS) 2>/dev/null || true
	@echo "perch removed ($(CONFIG) kept — it is user data)"

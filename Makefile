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
ICON      = $(HOME)/.local/share/icons/hicolor/scalable/apps
CONFDIR   = $(HOME)/.config/perch
CONFIG    = $(CONFDIR)/perch.toml

.PHONY: install uninstall

install:
	@mkdir -p $(LIB) $(BINDIR) $(APPS) $(AUTOSTART) $(ICON) $(CONFDIR)
	@rm -rf $(DEST)
	@cp -r perch $(DEST)
	@find $(DEST) -name __pycache__ -type d -exec rm -rf {} +
	@printf '#!/bin/sh\n# perch — installed launcher (make install)\nPYTHONPATH="$(LIB)" exec /usr/bin/python3 -m perch "$$@"\n' > $(BINDIR)/perch
	@chmod +x $(BINDIR)/perch
	@cp assets/perch.desktop $(APPS)/
	@cp assets/perch-autostart.desktop $(AUTOSTART)/
	@cp perch/icons/perch-cpu-symbolic.svg $(ICON)/
	@if [ ! -f $(CONFIG) ]; then cp assets/perch.toml $(CONFIG); echo "config template: $(CONFIG) — edit it for this machine (swap needs swap_dir)"; fi
	@echo "installed: 'perch' command, app-grid launcher, autostart observer (hidden)"

uninstall:
	@rm -rf $(DEST)
	@rm -f $(BINDIR)/perch $(APPS)/perch.desktop $(AUTOSTART)/perch-autostart.desktop $(ICON)/perch-cpu-symbolic.svg
	@echo "perch removed ($(CONFIG) kept — it is user data)"

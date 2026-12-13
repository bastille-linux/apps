# bastille-apps

GTK4 native apps for Bastille OS. Fetched by the first-boot wizard — not baked into the ISO.

| App | ID | Description |
|-----|----|-------------|
| Browser | `com.bastille.browser` | Tor+Zen hybrid privacy browser |
| Calendar | `com.bastille.calendar` | Offline calendar with Mail/Messages event detection |
| Documents | `com.bastille.documents` | LibreOffice Writer launcher with age decrypt |
| Files | `com.bastille.files` | File manager with age/GPG encryption badges |
| Maps | `com.bastille.maps` | Offline maps viewer |
| Communications | `com.bastille.communications` | Mail plus Signal / Session / GPG messaging hub |
| Music | `com.bastille.music` | Local music player (GStreamer) |
| Notes | `com.bastille.notes` | Encrypted notes — PIN lock + markdown preview |
| Presentations | `com.bastille.presentations` | LibreOffice Impress launcher |
| Settings | `com.bastille.settings` | System hardening configuration panel |
| Sheets | `com.bastille.sheets` | LibreOffice Calc launcher |
| Terminal | `com.bastille.terminal` | Multi-tab terminal (VTE) |
| Weather | `com.bastille.weather` | Privacy-first weather via wttr.in |

## Architecture

Apps are Python 3 + GTK4/libadwaita. Each app directory contains:
- `main.py` — the app executable (**self-contained**: the installer copies only this file and `icon.svg`)
- `manifest.json` — metadata, version, and runtime deps
- `icon.svg`

The ISO ships only the GTK4 runtime. The first-boot wizard fetches whichever apps the user selects and installs them to `/usr/local/bin/bastille-<name>`.

## Design

Every app follows the Bastille app designs (see `designs/reference/` and `designs/README.md`): a 40px titlebar with traffic lights and a centred title, flat `#0b0b0b / #151515 / #1a1a19` surfaces, 10% white borders, accent `#2a78d6`, Tabler icons. Weather uses its own night-sky design.

Because installs are single-file, the shared UI kit is **inlined** into each `main.py`:

| Path | Purpose |
|------|---------|
| `_shared/bui_core.py` | Theme CSS, window/titlebar helpers, sidebar items, tags, avatars, PIN pad, context menus, toasts, Pango text |
| `_shared/icons/*.svg` | Tabler icons bundled into the kit (add more with `tools/fetch_icons.sh <name>…`) |
| `tools/sync_bui.py` | Re-injects the kit between the `# >>> BUI` / `# <<< BUI` markers of every app |
| `tools/build_comms.py` | Regenerates `communications/main.py` from `mail/`, `messages/` and `communications/shell.py` |
| `tools/release.py` | Bumps versions (`--bump app …`) and refreshes `index.json` checksums |

Workflow: edit `_shared/` or an app, run `python3 tools/sync_bui.py`, (`python3 tools/build_comms.py` if Mail/Messages changed), then `python3 tools/release.py [--bump <apps>]`.

`settings` is built on the OS shell kit (`bastille-shell`) rather than the inlined one.

# App design targets

The HTML files in `reference/` are the approved Bastille app designs (canvas 1024 × 680) and the visual
acceptance target for the native GTK apps. Reproduce each design's composition, pane widths, titlebar,
control density, spacing and card treatment, while wiring controls to the app's real data and actions.

| Design | Native app source |
| --- | --- |
| `Messages.html` | `messages/main.py` (also embedded in `communications/main.py`) |
| `Music.html` | `music/main.py` |
| `Notes.html` | `notes/main.py` |
| `Calendar.html` | `calendar/main.py` |
| `Documents.html` | `documents/main.py` |
| `Files.html` | `files/main.py` |
| `Mail.html` | `mail/main.py` (also embedded in `communications/main.py`) |
| `Maps.html` | `maps/main.py` |
| `Presentations.html` | `presentations/main.py` |
| `Sheets.html` | `sheets/main.py` |
| `Weather.html` | superseded by the night-sky Weather design (`weather/main.py`) |

Settings, Browser and Terminal have no HTML in this folder; they follow the "Bastille Settings",
"Bastille Browser" and "Terminal" designs from the design library.

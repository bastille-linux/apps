# Hosted app design targets

The HTML files in `reference/` are the supplied static prototypes and the
visual acceptance target for the hosted apps. Reproduce each prototype's
composition, pane widths, titlebar, control density, spacing, and card treatment
in the GTK app, while wiring controls to the app's real data and actions. The
prototype canvas is 1024 × 680.

| Prototype | Native app source |
| --- | --- |
| `Messages.html` | `messages/main.py` |
| `Music.html` | `music/main.py` |
| `Notes.html` | `notes/main.py` |
| `Calendar.html` | `calendar/main.py` |
| `Documents.html` | `documents/main.py` |
| `Files.html` | `files/main.py` |
| `Mail.html` | `communications/main.py` and `mail/main.py` |
| `Maps.html` | `maps/main.py` |
| `Presentations.html` | `presentations/main.py` |
| `Sheets.html` | `sheets/main.py` |
| `Weather.html` | `weather/main.py` |

Weather is the exception: keep its forecast information, but use a clearly
Bastille-specific visual language instead of copying the Apple-like treatment.

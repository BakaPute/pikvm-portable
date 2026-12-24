# 6. Adding a module

[← Troubleshooting](5-troubleshooting.md) · [Home](../../README.en.md) · [History →](7-history.md) · [Français](../fr/6-modules.md)

A module is a folder `/usr/share/kvmd/extras/<name>/` (lowercase letters, digits, `_`). It can provide a web page, settings and a page on the display. The menu shows it within 30 s, without a restart.

```
extras/gpio/
  manifest.yaml     name, icon, settings
  web/index.html    web page (optional)
  ecran.py          display page (optional)
```

To try it, make the card writable with `rw`, then `ro` when finished. To keep it in this repository, put it in `pi/modules/` and add its name to `MODULES` in `pi/install.in.sh`.

## Web page and settings

```yaml
name: GPIO
description: One sentence for the home page
icon: modules/gpio/icone.svg
path: modules/gpio
place: 30          # menu order, negative = hidden
enabled: true      # or "daemon: my-service" to follow a systemd service
settings:
  - {key: duration, label: Duration, type: number, min: 1, max: 30, default: 5, unit: s}
  - {key: active, label: Active, type: switch, default: true, help: Help text}
  - {key: mode, label: Mode, type: select, default: a, options: [[a, Choice A], [b, Choice B]]}
  - {key: title, label: Title, type: text, default: ""}
```

`web/index.html` is served at `/modules/gpio/`, behind the PiKVM login. Settings automatically get their own tab in **Réglages** (Settings).

Shared styles and functions: `/portable/ui.css` and `/portable/ui.js`. The page reads its settings like this:

```js
import {get} from "/portable/ui.js";
const {duration} = (await get("/modules")).gpio.values;
```

A module with its own server adds an `nginx.ctx-server.conf` file, modelled on `extras/webterm`.

## Display page

```python
from commun import Refus
from ecran import Page, action, bascule, choix, info, lien, nombre, saisie

def pages(ecran):
    def card():
        # 'i': a title and up to 4 lines of 18 characters
        # 'g': gauges, in groups of three (name, percentage, text)
        return 'i', '21 °C', 'Relay open'

    def menu():
        return [action('Press Power', press, 'Press Power?'),        # optional confirmation
                bascule('Relay', state, change),                     # switch: change(True or False)
                nombre('Duration', 5, set_value, 1, 30, 1, 's'),     # number
                saisie('Name', rename),                              # text entry
                lien('More', other_menu),                            # submenu
                info('Version', '1.0')]

    return [Page('gpio', 'GPIO', card, menu, icon='', every=5)]
```

- An action may return a text, shown at the bottom of the display.
- `raise Refus('...')` shows a refusal.
- `ecran.qr(text, lines)`, `ecran.show(title, lines)` and `ecran.busy(text)` show a QR code, a text and a waiting screen.
- `choix(label, selected, work)` makes a list of options.
- `icon`: 16 lines of 16 characters, `#` for a lit pixel.

To load it: `systemctl restart portable-api`. The page appears in **Réglages > Écran**. A faulty page is skipped and reported there. The RP2040 needs no change.

# Flipper Face

![Flipper Face](store/banner.png)

A Pebble watchface that shows the Flipper Zero desktop: an orange LCD with black pixels, the status bar
and the dolphin's animations with their speech bubbles. A big clock and the date sit underneath.
It runs on Pebble Time 2 (`emery`), Pebble Round 2 (`gabbro`) and Pebble 2 Duo (`flint`, black on
white).

| Time 2 | Round 2 | 2 Duo |
| --- | --- | --- |
| ![](store/screenshots/emery_0_hacking.gif) | ![](store/screenshots/gabbro_0_hacking.gif) | ![](store/screenshots/flint_0_hacking.gif) |

**Get it:** [Flipper Face on the Pebble app store](https://apps.rePebble.com/5cab6917b6084121befaf5a6)

Unofficial fan project, not affiliated with Flipper Devices Inc.

## Features

- **Dolphin:** 22 of the dolphin's desktop animations. A new one every hour, picked by Flipper's
  weights.
- **Wrist flick:** works like pressing a button on the Flipper. The dolphin acts and talks in speech
  bubbles.
- **Status bar:** shows the watch battery (with the charging bolt), whether the phone is connected,
  and the time (12/24 h as the watch is set).
- **Low battery:** at 10% or less, Ms. Battery reads the breaking news.
- **Bedtime:** the dolphin sleeps on a schedule (default 23:00 to 7:00, to the minute, with optional
  different times for Friday and Saturday nights), and/or whenever the watch's Health sees you
  asleep. It gets up with the Wake up animation.
- **Music:** the DJ dolphin dances for as long as your phone plays music, with the song and artist
  under the clock in place of the date (shortened with "..." to fit). Android only, through the
  Pebble app's built-in music source.
- **Temperature:** next to the date, from the weather plugin chosen in the Pebble app (the month is
  dropped when both don't fit). Readings older than 3 hours are hidden.
- **Battery use:** by default it animates for 30 s after the face opens or after a flick, then holds
  the current frame.

## Settings

Open the face's settings (the gear in the Pebble app) for a live preview of the face. It is drawn the
way the watch draws it, for Time 2, Round 2 or 2 Duo (it starts on your watch). The page offers:

- **Browse the animations:** ◀ ▶ or tap a thumbnail. **Flick** plays the dolphin's action.
- **Rotation:** tick which animations take part, or **Always show** the one in the preview.
- **Screen colour** (colour watches): Orange (default), Chrome yellow, Rajah, Yellow, Pastel yellow,
  White, Inchworm, Picton blue.
- **Animate:** only on a flick, 10 s, 30 s, 1 min, or always.
- **Speech bubbles:** on or off.
- **DJ while music plays**, and **temperature** on or off.
- **Sleep:** what puts the dolphin to bed (the schedule, Health seeing you asleep, either, or never),
  bedtime and wake-up times, and separate weekend times.
- **Preview scenes:** Day, Music (the DJ with a sample song) and Bedtime.

Low battery comes first, then music, then bedtime; otherwise the rotation (or the animation you
picked) shows.

## Phone data and permissions

The temperature and the music state come from the Pebble app's plugin sources
(`Pebble.subscribeToSource` in `src/pkjs/index.js`): `weather/location` (its `temperature`) and
`music/track` (its `playing`, `title` and `artist`, Android only; titles are cut down to the
ASCII Flipper's fonts have). The face declares three optional permissions in
`package.json`, which the Pebble app asks about on install: **Location** (weather), **ReadMusic**
(music) and **Health** (sleep). Each feature quietly does nothing without its permission.

The phone sends the choices to the watch, and the watch keeps them.

## Where the art comes from

Everything on screen comes from Flipper's official firmware repo
([flipperdevices/flipperzero-firmware](https://github.com/flipperdevices/flipperzero-firmware)):

- **Animations:** `assets/dolphin`, with each animation's frame order, frame rate, passive/active
  frames, cooldown and bubbles from its `meta.txt`.
- **Fonts:** Flipper's four UI fonts (helvB08, haxrcorp4089, profont11, profont22), decoded from
  `lib/u8g2/u8g2_fonts.c`.
- **Status bar:** `Background_128x11` with the white underlay `gui_redraw_status_bar()` paints, and on
  top of it SD card, Bluetooth, clock and battery in Flipper's order and spacing.
- **Behaviour:** the animation logic is ported from `bubble_animation_view.c` and the bubble from
  `elements_bubble_str()`.

| Flipper | Watch |
| --- | --- |
| Battery icon and charging bolt | Watch battery and charging |
| Bluetooth connected/idle icon | Phone connected/disconnected |
| Desktop clock in the status bar | Follows the watch's 12/24 h setting |
| A button press makes the dolphin act | A wrist flick (same 2-tick delay and cooldown) |
| New animation after `Duration` (3600 s) | Same, weighted by each animation's `Weight` |
| — | `L1_BadBattery` at 10% battery or less, not charging |

## Per-watch layout

Each Flipper pixel is drawn as an S × S block straight into the framebuffer (`main.c`, `canvas_set`).

| Watch | Scene | Pixel size | Big clock |
| --- | --- | --- | --- |
| 2 Duo 144×168 | full 128×64 | 1 | profont22 ×2 |
| Time 2 200×228 | 100×64 window | 2 | profont22 ×3 |
| Round 2 260×260 | 112×64 window, centred | 2 | profont22 ×2, above the scene |

On the narrower screens, the 128-wide scene is cropped around the dolphin. Each animation's centre is
set in `FOCUS` in `build_assets.py`, read off the sheet `tools/crop_sheet.py` draws
(`build/crop_sheet.png`). Animations not listed there are centred on their ink. The status bar is
narrowed by dropping repeated columns (`status_bar()` in the build tool), and bubbles are pushed back
inside the window.

Each animation is packed as frame 0 plus every other frame XORed with frame 0, each LZSS-compressed.
That makes 138 KB for all 22, out of the 256 KB resource limit. The format is described at the top of
`build_assets.py`.

## Repository layout

```
flipper_face/            the Pebble project (generated data included, so it builds without the
                         Flipper repo); build/flipper_face.pbw is the installable face
  src/c/main.c           the face
  src/pkjs/index.js      settings: opens the page, sends the choices to the watch
  settings/page.html     the settings page; a line-for-line port of main.c's drawing for the preview
tools/build_assets.py    Flipper PNGs + meta + u8g2 fonts -> resources/data/anim_NN.bin,
                         src/c/gen_assets.h, src/pkjs/flipper_data.js (same data for the preview),
                         package.json media list, build/fonts.png
tools/build_settings_page.py  packs settings/page.html into src/pkjs/settings_page.js
tools/crop_sheet.py      every animation with the Time 2 / Round 2 windows, for tuning FOCUS
tools/settings_test_page.js   (node) build/settings_<platform>.html: the page filled in, for a browser
tools/emu_shots.sh       (WSL) build, install on an emulator, 3 screenshots into build/shots
tools/emu_settings.sh    (WSL) send settings to the emulator and screenshot, e.g. ANIM_PIN=11 PAPER=219
tools/store_shots.sh     (WSL) candidate store screenshots into build/store_raw
tools/store_art.py       store/icon_large.png, icon_small.png
tools/menu_icons.py      watchface menu icon options (store/menu_icons); the face uses a hand-made
                         colour icon (resources/images/menu_icon~color.png) and option 2 on the 2 Duo
tools/banners.py         banner options in store/banners (store/banner.png is banner_3)
tools/render_face.py     Python port of main.c's drawing: store GIFs (`gif`), and `check` diffs it
                         against an emulator screenshot (pixel-exact on all three watches)
tools/match_shot.py      which Flipper frame a screenshot shows (decoder check)
tools/sheet.py           grid of screenshots, for picking
store/                   app store listing text, icons, banner, screenshots and GIFs
```

## Building

The generated files are checked in, so building the face only needs the Pebble SDK:

```sh
cd flipper_face
pebble build                      # -> build/flipper_face.pbw
pebble install --phone <phone IP>
```

To regenerate the data from Flipper's repo (to change animations, fonts or crops), clone the parts
it uses into `source/fw`:

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/flipperdevices/flipperzero-firmware.git source/fw
git -C source/fw sparse-checkout set assets/dolphin assets/icons lib/u8g2
python -I tools/build_assets.py source/fw flipper_face
python -I tools/build_settings_page.py
```

To add or swap animations, edit `ANIMS` in `build_assets.py`. `L1_BadBattery` must stay last.

## Publishing

`store/listing.md` has the name, description and release notes. To upload with the store's CLI:

```sh
cd flipper_face
pebble publish --non-interactive --name "Flipper Face" \
  --description "$(sed -n '/^## Description/,/^## Release/p' ../store/listing.md | sed '1d;$d')" \
  --source https://github.com/CATEIN/flipperface \
  --icon-small ../store/icon_small.png --icon-large ../store/icon_large.png \
  --screenshots ../store/screenshots/*.png --release-notes "First release."
```

## License

GPL-3.0 (see `LICENSE`). Flipper Zero's firmware and assets are GPL-3.0, and this face includes
them, so it is GPL-3.0 too. The u8g2 fonts carry their own BSD-style licences.

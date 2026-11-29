# App store listing

Copy these into the repebble developer portal (or pass them to `pebble publish`, see the README).

- **Name:** Flipper Face
- **Type:** Watchface
- **Platforms:** Pebble Time 2 (emery), Pebble Round 2 (gabbro), Pebble 2 Duo (flint)
- **Version:** 1.2.0
- **Source:** https://github.com/CATEIN/flipperface
- **Icons:** `icon_large.png` (144×144), `icon_small.png` (48×48)
- **Banner:** `banner.png` (720×320)
- **Screenshots:** `screenshots/<platform>_N_<animation>.png`, 5 per platform
- **GIFs:** `screenshots/<platform>_0_hacking.gif`, one per platform (made by `tools/render_face.py gif`)

## Short description

The Flipper Zero desktop on your wrist: the dolphin's animations, speech bubbles and status bar.

## Description

The Flipper Zero desktop as a Pebble watchface. Black pixels on an orange LCD, the status bar along
the top, and the dolphin living its life underneath, with a big clock and the date below.

- 22 of the dolphin's desktop animations from Flipper's firmware. A new one every hour, picked the
  way the Flipper picks them.
- Flick your wrist to make the dolphin act, just as pressing a button does on the Flipper. Speech
  bubbles included.
- The status bar shows the watch battery (with the charging bolt), whether your phone is connected,
  and the time.
- At 10% battery, Ms. Battery reads the breaking news.
- The dolphin goes to bed at bedtime (and/or whenever your watch sees you asleep), and gets up in the
  morning. Set the times to the minute, with different ones at weekends.
- The DJ dolphin dances while your phone plays music, with the song and artist under the clock
  (Android).
- The temperature from your Pebble app's weather, next to the date.
- Settings with a live preview: browse every animation, choose which ones rotate or keep one, pick
  the screen colour, hide the speech bubbles, set its sleep schedule, and choose how long it animates.
- Pixel-exact Flipper art, fonts and status bar, taken from Flipper's open-source firmware.

Unofficial fan project, not affiliated with Flipper Devices Inc. Flipper Zero's art and fonts are
GPL-3.0, and so is this face. Source on GitHub.

## Release notes (1.2.0)

The DJ dolphin keeps dancing for as long as your music plays, and the song and artist show under the
clock. Bedtime and wake-up can be set to the minute, with different times at weekends, and you can
choose whether the schedule, your watch's sleep tracking, or both put the dolphin to bed.

## Release notes (1.1.0)

The dolphin now follows your day: it sleeps at bedtime (and when your watch sees you asleep), wakes
up in the morning, and DJs while your phone plays music (Android). The temperature from the Pebble
app's weather sits next to the date. New settings for bedtime, music and temperature.

## Release notes (1.0.0)

First release.

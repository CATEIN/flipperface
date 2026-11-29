#!/usr/bin/env bash
# Candidate app store screenshots (run in WSL): for each animation, pin it (which also plays its
# action) and take a few shots while the bubbles show. Output: build/store_raw/<platform>_<anim>_<n>.png
# Usage: tools/store_shots.sh <platform> <anim index>...
export PATH="$HOME/.local/bin:$PATH"
here="$(cd "$(dirname "$0")/.." && pwd)"
p=$1; shift
out="$here/build/store_raw"
mkdir -p "$out"
cd "$here/flipper_face" || exit 1
pebble build 2>&1 | grep -E "error|failed" && exit 1
for attempt in 1 2 3 4 5; do
  pebble install --emulator "$p" 2>&1 | grep -q "App install succeeded" && break
  sleep 5
done
pebble emu-set-time --emulator "$p" 10:08:00 >/dev/null 2>&1
pebble emu-battery --emulator "$p" --percent 80 >/dev/null 2>&1
pebble emu-bt-connection --emulator "$p" --connected yes >/dev/null 2>&1
sleep 2
for a in "$@"; do
  bash "$here/tools/emu_settings.sh" "$p" tmp ANIM_PIN=$a PAPER=244 AWAKE=255 BUBBLES=1 MUSIC=0 TEMP=s:21 >/dev/null
  for n in 1 2 3 4 5; do
    pebble screenshot --emulator "$p" --no-open "$out/${p}_${a}_${n}.png" >/dev/null 2>&1
    sleep 0.6
  done
done
echo "shots $p"

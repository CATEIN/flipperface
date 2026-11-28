#!/usr/bin/env bash
# Build, install on an emulator and screenshot (run in WSL). Usage: tools/emu_shots.sh <platform> [tag]
export PATH="$HOME/.local/bin:$PATH"
here="$(cd "$(dirname "$0")/.." && pwd)"
cd "$here/flipper_face" || exit 1
p=$1; tag=${2:-shot}
out="$here/build/shots"
mkdir -p "$out"
pebble build 2>&1 | grep -E "error|failed" && exit 1
for attempt in 1 2 3 4 5; do
  pebble install --emulator "$p" 2>&1 | grep -q "App install succeeded" && break
  sleep 5
done
sleep 2
for s in 1 2 3; do pebble screenshot --emulator "$p" --no-open "$out/${p}_${tag}$s.png" >/dev/null 2>&1; sleep 1.5; done
echo shots done

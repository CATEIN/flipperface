#!/usr/bin/env bash
# Send settings or live data to the face running on an emulator and screenshot it (run in WSL,
# after emu_shots.sh). Values are sent as integers; prefix one with s: to send it as text.
# Usage: tools/emu_settings.sh <platform> <name> KEY=VALUE...
#   e.g. ANIM_PIN=11 PAPER=219 AWAKE=255     TEMP=s:72 MUSIC_PLAYING=1
export PATH="$HOME/.local/bin:$PATH"
here="$(cd "$(dirname "$0")/.." && pwd)"
cd "$here/flipper_face" || exit 1
p=$1; name=$2; shift 2
# send-app-message wants numeric keys: look the names up in the built app's appinfo.json
read -r ints strs < <(python3 -c '
import json, sys
keys = json.load(open("build/appinfo.json"))["messageKeys"]
ints, strs = [], []
for a in sys.argv[1:]:
    k, v = a.split("=", 1)
    (strs if v.startswith("s:") else ints).append("%d=%s" % (keys[k], v[2:] if v.startswith("s:") else v))
print(",".join(ints) or "-", ",".join(strs) or "-")' "$@")
args=()
[ "$ints" != "-" ] && args+=(--int ${ints//,/ })
[ "$strs" != "-" ] && args+=(--string ${strs//,/ })
pebble send-app-message --emulator "$p" --app-uuid "$(python3 -c 'import json; print(json.load(open("package.json"))["pebble"]["uuid"])')" \
  "${args[@]}" 2>&1 | grep -iE "error|fail|invalid"
sleep 1
pebble screenshot --emulator "$p" --no-open "$here/build/shots/${p}_${name}.png" >/dev/null 2>&1
echo "shot $name"

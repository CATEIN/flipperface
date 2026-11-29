#!/usr/bin/env bash
# Send settings or live data to the face running on an emulator and screenshot it (run in WSL,
# after emu_shots.sh). Values are sent as integers; prefix one with s: to send it as text.
# Usage: tools/emu_settings.sh <platform> <name> KEY=VALUE...
#   e.g. ANIM_PIN=11 PAPER=219 AWAKE=255     TEMP=s:72 MUSIC_PLAYING=1 "MUSIC_TITLE=s:Song name"
export PATH="$HOME/.local/bin:$PATH"
here="$(cd "$(dirname "$0")/.." && pwd)"
cd "$here/flipper_face" || exit 1
p=$1; name=$2; shift 2
# send-app-message wants numeric keys: look the names up in the built app's appinfo.json
python3 - "$p" "$@" <<'EOF' 2>&1 | grep -iE "error|fail|invalid"
import json, subprocess, sys
platform, pairs = sys.argv[1], sys.argv[2:]
keys = json.load(open("build/appinfo.json"))["messageKeys"]
uuid = json.load(open("package.json"))["pebble"]["uuid"]
ints, strs = [], []
for a in pairs:
    k, v = a.split("=", 1)
    if v.startswith("s:"):
        strs.append("%d=%s" % (keys[k], v[2:]))
    else:
        ints.append("%d=%s" % (keys[k], v))
cmd = ["pebble", "send-app-message", "--emulator", platform, "--app-uuid", uuid]
if ints:
    cmd += ["--int"] + ints
if strs:
    cmd += ["--string"] + strs
subprocess.run(cmd)
EOF
sleep 1
pebble screenshot --emulator "$p" --no-open "$here/build/shots/${p}_${name}.png" >/dev/null 2>&1
echo "shot $name"

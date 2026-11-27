#!/bin/sh
# One command: The Line in the Sea · Rama Setu (3D Map Explainer)
#   sh build.sh               map data and voice if missing + speech check, cues, events, picture, mix, master, subtitles, checks, poster
#   FETCH=1 sh build.sh       re-download every map tile and rebuild the terrain assets first
#   VOICE=1 sh build.sh       regenerate the narration before the check
#   WORKERS=3 sh build.sh     render workers (default 3)
# Needs the Lemo-Opuscar library (LIB) with its core, voice and music tiers, ffmpeg 7+, and the VSCO 2 CE, VCSL and FreePats sample libraries.
set -e
LIB=${LIB:-/root/lemo-opuscar}
export LIB
HERE=$(cd "$(dirname "$0")" && pwd)
[ -f "$LIB/core/render/video.mjs" ] || { echo "set LIB to the Lemo-Opuscar library folder"; exit 1; }
PY="$LIB/.venv/bin/python"
NAME=rama-setu
WORKERS=${WORKERS:-3}
cd "$LIB"
mkdir -p "$HERE/out/voice" "$HERE/raw" "$HERE/assets"

# map data (public tiles, see CREDITS); every download is logged in raw/manifest.jsonl
if [ "${FETCH:-0}" = "1" ] || [ ! -f "$HERE/assets/detail_height.bin" ]; then
  "$PY" -I "$HERE/tools/fetch.py" "$HERE"; "$PY" -I "$HERE/tools/prep.py" "$HERE"; "$PY" -I "$HERE/tools/bake.py" "$HERE"
fi

# narration: Kokoro bm_george, one clip per line; every clip must pass the speech-to-text check
if [ "${VOICE:-0}" = "1" ] || [ ! -f "$HERE/out/voice/v11.wav" ]; then
  "$PY" core/tts/tts.py "$HERE/voice/lines.json" "$HERE/out/voice"
fi
HF_HUB_DISABLE_XET=1 "$PY" core/tts/asr_check.py "$HERE/voice/lines.json" "$HERE/out/voice" --lang en
python3 "$HERE/tools/cues.py"

# events, picture, sound, master, subtitles
"$PY" core/audio/sampler.py --need "$HERE/mix.py" || true
node core/render/events.mjs "$HERE"
node core/render/video.mjs "$HERE" --fps 24 --workers "$WORKERS" --out "$HERE/out/video.mp4"
"$PY" "$HERE/mix.py"
sh core/render/mux.sh "$HERE/out/video.mp4" "$HERE/out/mix-full.wav" "$HERE/$NAME.mp4" 24 1
"$PY" core/render/srt.py "$HERE/voice/cues.json" "$HERE/subtitles_en.srt"

# checks and poster (rendered without the subtitle shelf)
node core/render/readcheck.mjs "$HERE" > "$HERE/out/readcheck.txt" && echo "readcheck ok" || { tail -20 "$HERE/out/readcheck.txt"; exit 1; }
node core/render/still.mjs "$HERE" 37.5 --q nosubs=1 --out "$HERE/out/poster" > /dev/null
ffmpeg -v error -y -i "$HERE/out/poster/t_37.5.jpg" -q:v 3 "$HERE/poster.jpg"
echo "done: $HERE/$NAME.mp4"

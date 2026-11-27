#!/bin/sh
# Replace frame-exact slices of the rendered picture with re-rendered ones (after a fix that touched only a few seconds).
# usage: sh tools/splice.sh <base.mp4> <out.mp4> <t0:t1:slice.mp4> ...   (times in seconds, on the 24 fps grid, in order)
# Slices come from: node core/render/video.mjs <project> --q 't0=A&t1=B' --out slice.mp4   (the page draws film time t0 + t)
set -e
BASE=$1; OUT=$2; shift 2
FPS=24
N=$(ffprobe -v error -select_streams v -count_packets -show_entries stream=nb_read_packets -of csv=p=0 "$BASE")
inputs="-i $BASE"; filt=""; parts=""; k=0; prev=0; idx=1
for s in "$@"; do
  a=${s%%:*}; rest=${s#*:}; b=${rest%%:*}; f=${rest#*:}
  fa=$(python3 -c "print(round($a*$FPS))"); fb=$(python3 -c "print(round($b*$FPS))")
  if [ "$fa" -gt "$prev" ]; then filt="$filt[0:v]trim=start_frame=$prev:end_frame=$fa,setpts=PTS-STARTPTS[p$k];"; parts="$parts[p$k]"; k=$((k+1)); fi
  inputs="$inputs -i $f"
  filt="$filt[$idx:v]trim=start_frame=0:end_frame=$((fb-fa)),setpts=PTS-STARTPTS[p$k];"; parts="$parts[p$k]"; k=$((k+1)); idx=$((idx+1))
  prev=$fb
done
if [ "$prev" -lt "$N" ]; then filt="$filt[0:v]trim=start_frame=$prev:end_frame=$N,setpts=PTS-STARTPTS[p$k];"; parts="$parts[p$k]"; k=$((k+1)); fi
ffmpeg -v error -y $inputs -filter_complex "$filt${parts}concat=n=$k:v=1:a=0[v]" -map '[v]' -r $FPS -c:v libx264 -preset medium -crf 14 -pix_fmt yuv420p "$OUT"
echo "spliced $k parts → $OUT ($(ffprobe -v error -select_streams v -count_packets -show_entries stream=nb_read_packets -of csv=p=0 "$OUT") frames, base $N)"

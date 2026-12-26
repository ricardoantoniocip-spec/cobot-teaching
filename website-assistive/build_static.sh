#!/bin/sh
# The website without any paid service, for a free host (Render): the home page, its pictures and video.
# Kimmy isn't in it: /kimmy and every Kimmy link open the free app. Needs nothing outside this repository.
#   sh website-assistive/build_static.sh OUT_DIR
set -eu
here=$(cd "$(dirname "$0")" && pwd); out=$1; app=https://ricardocipriano-kimmy.static.hf.space/
rm -rf "$out"; mkdir -p "$out/media"
sed "s#href=\"/kimmy/\"#href=\"$app\"#g" "$here/index.html" > "$out/index.html"
grep -q 'href="/kimmy' "$out/index.html" && { echo "a link still goes to /kimmy" >&2; exit 1; }
[ "$(grep -c "href=\"$app\"" "$out/index.html")" -ge 2 ] || { echo "the Kimmy links are missing" >&2; exit 1; }
cp "$here"/media/*.jpg "$here"/media/*.mp4 "$out/media/"
mkdir "$out/kimmy"; cat > "$out/kimmy/index.html" <<H      # old links to /kimmy keep working on any host
<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Kimmy</title>
<meta http-equiv="refresh" content="0;url=$app"><link rel="canonical" href="$app">
<p style="font:18px system-ui;text-align:center;margin-top:30vh"><a href="$app">Talk to Kimmy</a></p>
H
for f in $(grep -o 'media/[a-zA-Z0-9._-]*' "$out/index.html" | sort -u); do [ -s "$out/$f" ] || { echo "missing $f" >&2; exit 1; }; done
echo "ready: $out"

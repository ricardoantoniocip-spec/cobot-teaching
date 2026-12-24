#!/bin/sh
# Puts together everything that is online at robotonic.eu: the home page, its videos, and Kimmy at /kimmy.
# Always deploy this whole folder: a deploy replaces the site, so anything left out disappears from it.
#   sh website-assistive/build_site.sh OUT_DIR [PROJECT_FILES_DIR]
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd); out=$1; files=${2:-/mnt/project-files}
[ -e "$out" ] && { echo "$out already exists" >&2; exit 1; }
mkdir -p "$out/public/media" "$out/netlify/functions"
cp "$repo/website-assistive/index.html" "$out/public/"
cp "$repo"/website-assistive/media/*.jpg "$out/public/media/"
cp "$files/kimmy/kimmy-twin-demo-male-voice.mp4" "$out/public/media/kimmy-demo-simulation.mp4"
cp "$files/arm-sim/new-arm-cad-cup-to-mouth-25degs.mp4" "$out/public/media/arm-v6-simulation.mp4"
cp "$files/arm-full-cad/v6/kimmy-arm-assembly.mp4" "$out/public/media/arm-assembly.mp4"
cp -r "$repo/website-kimmy/public" "$out/public/kimmy"
rm -rf "$out/public/kimmy/audio"; mkdir "$out/public/kimmy/audio"
for v in paul george michael; do for l in en nl pt; do cp "$files/kimmy/website-voice/$v.$l.mp3" "$files/kimmy/website-voice/$v.$l.json" "$out/public/kimmy/audio/"; done; done
# the page may be opened as /kimmy, without the last slash
sed -i 's#<meta charset="utf-8">#&<base href="/kimmy/">#' "$out/public/kimmy/index.html"
sed 's#../../public/speech.js#../../public/kimmy/speech.js#' "$repo/website-kimmy/netlify/functions/kimmy.mts" > "$out/netlify/functions/kimmy.mts"
cp "$repo/website-kimmy/package.json" "$repo/website-kimmy/package-lock.json" "$out/"
cat > "$out/netlify.toml" <<'T'
[build]
  publish = "public"
  command = ""
[functions]
  directory = "netlify/functions"
  node_bundler = "esbuild"
T
# every file the pages name must be there
cd "$out/public"; for f in $(grep -o 'media/[a-zA-Z0-9._-]*' index.html | sort -u); do [ -s "$f" ] || { echo "missing $f" >&2; exit 1; }; done
echo "ready: $out"

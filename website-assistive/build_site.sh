#!/bin/sh
# Puts together everything that is online at robotonic.eu: the home page, its video, and Kimmy at /kimmy.
# Always deploy this whole folder: a deploy replaces the site, so anything left out disappears from it.
#   sh website-assistive/build_site.sh OUT_DIR [PROJECT_FILES_DIR]
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd); out=$1; files=${2:-/mnt/project-files}
[ -e "$out" ] && { echo "$out already exists" >&2; exit 1; }
mkdir -p "$out/public/media" "$out/netlify/functions"
cp "$repo/website-assistive/index.html" "$out/public/"
cp "$repo"/website-assistive/media/*.jpg "$out/public/media/"
cp "$files/kimmy/kimmy-demo-v7.2-voice2.mp4" "$out/public/media/kimmy-demo-simulation.mp4"
cp -r "$repo/website-kimmy/public" "$out/public/kimmy"
rm -rf "$out/public/kimmy/audio"; mkdir "$out/public/kimmy/audio"
tar -xf "$files/kimmy/website-voice.tar" -C "$out/public/kimmy/audio" --wildcards '*george.en.*' '*george.nl.*' '*tugao.pt.*'   # the chosen voices; the tar also holds others
# The page plays sentences by byte position, so a pack must be exactly as long as its index says. (Loose .mp3 files copied
# through the project folder get a tag added at the front, which shifts every sentence. That is why they travel in a tar.)
python3 - "$out/public/kimmy/audio" <<'P'
import json, pathlib, sys
packs = sorted(pathlib.Path(sys.argv[1]).glob("*.json"))
assert len(packs) == 3, "expected 3 voice packs: en, nl, pt"
for f in packs:
    index, size = json.loads(f.read_text()), f.with_suffix(".mp3").stat().st_size
    assert max(a + n for a, n in index.values()) == size, f"{f.stem}: recordings and index don't match"
P
# the page may be opened as /kimmy, without the last slash
sed -i 's#<meta charset="utf-8">#&<base href="/kimmy/">#' "$out/public/kimmy/index.html"
sed 's#../../public/speech.js#../../public/kimmy/speech.js#' "$repo/website-kimmy/netlify/functions/kimmy.mts" > "$out/netlify/functions/kimmy.mts"
cp "$repo/website-kimmy/netlify/functions/hear.mts" "$out/netlify/functions/"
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

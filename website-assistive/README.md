# Robotonic one-page website (assistive arm)

One static page: `index.html` (Inter from Google Fonts, system font on Apple devices), plus `media/` (demo video + poster). To deploy, run `sh website-assistive/build_site.sh OUT_DIR` and deploy that folder: it adds the videos and Kimmy (`website-kimmy/`, live at /kimmy). Never deploy this folder alone, or /kimmy disappears. Style: clean product-page layout (2026-12-22), teal accent.

- Contact email: Ricardo.Cipriano@robotonic.eu (Zoho, since 2026-12-22).
- Live: https://robotonic.eu (Netlify project "robotonic", deployed by upload, not linked to this repo).
- Look at it: open `index.html` in a browser.
- The older 5-page site in `website/` is about the earlier cobot-teaching idea.

## Free hosting options (not done yet, ask Ricardo first)
- GitHub Pages: repo Settings > Pages, serve this folder (repo must be public, or use a separate public repo).
- Netlify Drop or Cloudflare Pages: drag this folder in.
A custom domain (for example robotonic.eu or .pt, if free) costs about EUR 10-15 per year; check availability before choosing.

Rules: no employer mention, no invented customers, numbers or team. "Not a medical device" stays in the footer until certified.
- `build_site.sh` takes these from project files, because *.mp4 is not in git: the demo (`kimmy/kimmy-demo-v7.2.mp4`), the assembly film (`arm-full-cad/v6/kimmy-arm-assembly.mp4`, still version 6) and the recordings of Kimmy's voice (`kimmy/website-voice.tar`).
- `media/arm-design.jpg` (arm v7.2), `media/meet-kimmy.jpg` and the demo are made from the simulation page; scripts in project files `kimmy/simulator-src/website-media/`.

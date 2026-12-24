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
- Video: `media/kimmy-demo-simulation.mp4` is not in git (*.mp4 is ignored). Copy it from project files `kimmy/kimmy-twin-demo-male-voice.mp4` into `media/` before deploying.
- Arm simulation video: `media/arm-v6-simulation.mp4` (also not in git). Copy from project files `arm-sim/new-arm-cad-cup-to-mouth-25degs.mp4`.
- Assembly animation: `media/arm-assembly.mp4` (not in git). Copy from project files `arm-full-cad/v6/kimmy-arm-assembly.mp4`.

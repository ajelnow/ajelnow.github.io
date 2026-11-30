Static news site. `python3 build.py` (stdlib only) reads the channel RSS, merges into data/videos.json (archive), writes dist/.
Env: SITE_URL (final public URL, no trailing slash), SITE_NAME, CHANNEL_ID.
Hosting: Cloudflare Pages (build cmd `python3 build.py`, output `dist`) or GitHub Pages via .github/workflows/update.yml (rebuilds every 30 min).

# Fancy-word (hyperframes) render — deploy & verify

Fancy titles (`templateId != null`) render real HTML/CSS animations to an alpha MOV via
[hyperframes](https://www.npmjs.com/package/hyperframes) driving headless Chromium
(`backend/render/fancytext.py`). When the toolchain is missing the render fails and the title
degrades to a **coloured ASS title** (`_recolor_from_template` in `backend/render/compiler.py`)
— correct colour, no animation. So this feature is additive: if anything below is wrong, clips
still render, just without the animated fx.

## What the image ships (Dockerfile)

- **Node 22** (hyperframes `engines.node >= 22`) via NodeSource.
- **chromium** + `fonts-liberation` from Debian (arch-agnostic; `google-chrome-stable` is
  amd64-only). apt pulls Chromium's runtime libraries.
- **hyperframes@0.7.37** warmed into the npx cache at build time (`npx --yes hyperframes@0.7.37
  --version`) so a render never downloads it at request time.
- `HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium` — hyperframes reads this env and uses it as
  Chromium's `executablePath`, so it does not fetch its own Chrome-for-Testing.
- Runs as **root**; hyperframes launches Chrome with `--no-sandbox` and `--disable-dev-shm-usage`
  already, so no non-root user and no `shm_size` bump are needed.

## Cost / expectations

- Image grows ~700 MB–1 GB (Node + Chromium + puppeteer-core/sharp/onnxruntime).
- A draft fancy render is **minutes**, not seconds (Chrome screenshots one frame per animation
  frame). Each hyperframes worker is a separate Chrome (~256 MB RAM). The box is 16 vCPU / 32 GB.
- The fx templates load **Noto Sans TC from Google Fonts at render time**, so the instance needs
  outbound HTTPS to `fonts.googleapis.com` / `fonts.gstatic.com`. Without egress the CJK glyphs
  fall back to tofu. (Chosen over vendoring the font to keep the image lean.)

## Verify after deploy

```bash
# 1. toolchain present inside the running container
sudo docker compose exec <svc> bash -lc 'node --version && chromium --version && \
  echo "$HYPERFRAMES_BROWSER_PATH" && npx --yes hyperframes@0.7.37 --version'

# 2. end-to-end: open a clip that has a fancy title in the editor, hit ▶ (play).
#    First render takes minutes; the played mp4 should show the animated fx (not flat text).

# 3. if it still looks like flat coloured text, the fancy render fell back — check the render
#    job warnings for: "花字模板 <id> render 失敗，已改用純文字標題（套用模板配色）"
```

## Debug if it falls back

- `chromium --version` fails inside the container → Chromium or its libs did not install.
- hyperframes tries to download a browser / times out → `HYPERFRAMES_BROWSER_PATH` not set or
  wrong path; confirm `/usr/bin/chromium` exists.
- CJK renders as tofu → the instance cannot reach Google Fonts; confirm outbound HTTPS egress.
- Render times out → bump `PRODUCER_PUPPETEER_PROTOCOL_TIMEOUT_MS` / `--browser-timeout`
  (see `npx hyperframes render --help`).

FROM python:3.12-slim

# ── base tooling ──────────────────────────────────────────────────────────────
# ffmpeg brings both ffmpeg and ffprobe (create_session probes duration with ffprobe).
# curl/gnupg/ca-certificates add the NodeSource repo and let headless Chrome fetch the fx
# templates' Google Fonts (Noto Sans TC) over HTTPS at render time.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg ca-certificates curl gnupg \
 && rm -rf /var/lib/apt/lists/*

# ── fancy-word (hyperframes) render toolchain ─────────────────────────────────
# Fancy titles (templateId != null) render real HTML/CSS animations to an alpha MOV via
# hyperframes → headless Chrome (backend/render/fancytext.py). Without this the render
# degrades to a coloured ASS title. Three pieces: Node >=22 (hyperframes engines), a system
# Chromium for it to drive, and the pinned hyperframes itself.
#
# chromium (not google-chrome-stable) ships for both amd64 and arm64 and apt pulls its own
# runtime libraries; google-chrome-stable is amd64-only. hyperframes already launches Chrome
# with --no-sandbox, so running as root in the container needs no non-root restructure.
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
 && apt-get install -y --no-install-recommends nodejs chromium fonts-liberation \
 && rm -rf /var/lib/apt/lists/*

# Pin hyperframes to the exact version fancytext.py invokes and warm the npx cache at build
# time, so a render never downloads it over the network at request time. Point hyperframes at
# the system Chromium so it does not fetch its own Chrome-for-Testing.
ENV HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium
RUN npx --yes hyperframes@0.7.37 --version

# ── app ───────────────────────────────────────────────────────────────────────
WORKDIR /app
COPY pyproject.toml ./
COPY backend ./backend
RUN pip install --no-cache-dir .

# assets/ is untracked and created at runtime by create_app() (mkdir parents exist_ok);
# do NOT COPY it — it is absent on fresh checkouts.
ENV PRISM_DATA_DIR=/data
EXPOSE 8000
CMD ["uvicorn", "backend.api.app:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim

# ffmpeg brings both ffmpeg and ffprobe (create_session probes duration with ffprobe)
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY backend ./backend
RUN pip install --no-cache-dir .

# assets/ is untracked and created at runtime by create_app() (mkdir parents exist_ok);
# do NOT COPY it — it is absent on fresh checkouts.
ENV PRISM_DATA_DIR=/data
EXPOSE 8000
CMD ["uvicorn", "backend.api.app:app", "--host", "0.0.0.0", "--port", "8000"]

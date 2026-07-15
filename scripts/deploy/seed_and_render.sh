#!/bin/bash
# Full-PRISM end-to-end proof: pull a source video from S3, cut a short sample,
# then upload -> process -> render -> fetch the rendered clip.
# Runs ON the instance. Env: AWS_ACCESS_KEY_ID/SECRET = prism-s3-reader; API on localhost:8000.
set -euo pipefail

BUCKET=hackathon-519286399668-us-east-1-an
ID=${1:-3654414}
API=http://localhost:8000
SAMPLE_SECONDS=${2:-480}   # 8-minute sample (never multipart-test the 4GB original)

jqpy() { python3 -c "import sys,json;print(json.load(sys.stdin)$1)"; }

# poll GET /api/jobs/{id} until status is a terminal value (done|error)
wait_job() {
  local jid="$1" label="$2" st
  while true; do
    st=$(curl -sS "$API/api/jobs/$jid" | jqpy '["status"]')
    case "$st" in
      done)  echo "$label: done"; return 0 ;;
      error) echo "$label: ERROR"; curl -sS "$API/api/jobs/$jid"; return 1 ;;
      *)     echo "$label: $st …"; sleep 5 ;;
    esac
  done
}

echo "== fetch source $ID from s3 =="
aws s3 cp "s3://$BUCKET/${ID}_video.mp4" /tmp/src.mp4
aws s3 cp "s3://$BUCKET/${ID}_log.csv"   /tmp/src.csv
ffmpeg -y -v error -i /tmp/src.mp4 -t "$SAMPLE_SECONDS" -c copy /tmp/sample.mp4

echo "== POST /api/sessions =="
SID=$(curl -sS -X POST "$API/api/sessions" \
  -F "video=@/tmp/sample.mp4" -F "log=@/tmp/src.csv" \
  -F "streamerId=$ID" -F "streamerName=streamer-$ID" -F "title=e2e-$ID" \
  | jqpy '["sessionId"]')
echo "sessionId=$SID"

echo "== process =="
PJID=$(curl -sS -X POST "$API/api/sessions/$SID/process" | jqpy '["jobId"]')
wait_job "$PJID" process

echo "== pick a clip =="
CLIP=$(curl -sS "$API/api/sessions/$SID/clips" | jqpy '[0]["id"]')
echo "clipId=$CLIP"

echo "== render =="
RJID=$(curl -sS -X POST "$API/api/clips/$CLIP/render" | jqpy '["jobId"]')
wait_job "$RJID" render

echo "== fetch rendered video =="
curl -sS -o /tmp/out.mp4 "$API/api/clips/$CLIP/video"
echo "rendered bytes: $(stat -c%s /tmp/out.mp4)"

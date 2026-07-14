#!/usr/bin/env bash

set -euo pipefail

readonly SECRET_NAME="PR_WEBHOOK_URL"

usage() {
  cat <<'EOF'
Usage: ./scripts/configure-pr-webhook.sh [OWNER/REPO]

Interactively create or replace the PR_WEBHOOK_URL GitHub Actions secret.
When OWNER/REPO is omitted, the repository is detected from the current Git
working tree.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

if (( $# > 1 )); then
  usage >&2
  exit 2
fi

if [[ ! -t 0 ]]; then
  echo "Error: run this script interactively so gh can securely prompt for the webhook URL." >&2
  exit 1
fi

if ! command -v gh >/dev/null 2>&1; then
  echo "Error: GitHub CLI (gh) is required." >&2
  echo "Install it from https://cli.github.com/ and run gh auth login." >&2
  exit 1
fi

if ! gh auth status --hostname github.com >/dev/null 2>&1; then
  echo "Error: gh is not authenticated with github.com." >&2
  echo "Run: gh auth login --hostname github.com" >&2
  exit 1
fi

if (( $# == 1 )); then
  repository="$1"
else
  if ! repository="$(gh repo view --json nameWithOwner --jq '.nameWithOwner' 2>/dev/null)"; then
    echo "Error: could not detect a GitHub repository from the current directory." >&2
    echo "Pass one explicitly: $0 OWNER/REPO" >&2
    exit 1
  fi
fi

if [[ "${repository}" != */* ]]; then
  echo "Error: repository must use the OWNER/REPO format." >&2
  exit 2
fi

printf 'Repository: %s\n' "${repository}"
printf 'Secret:     %s\n\n' "${SECRET_NAME}"
printf 'This will create or replace the GitHub Actions secret.\n'
read -r -p 'Continue? [y/N] ' confirmation

case "${confirmation}" in
  y | Y | yes | YES | Yes) ;;
  *)
    echo "Cancelled."
    exit 0
    ;;
esac

printf '\nPaste the HTTPS webhook URL when gh prompts for the secret value.\n'
printf 'The value will not be written to this repository or passed as a command-line argument.\n\n'

gh secret set "${SECRET_NAME}" \
  --app actions \
  --repo "${repository}"

printf '\nConfigured %s for %s.\n' "${SECRET_NAME}" "${repository}"

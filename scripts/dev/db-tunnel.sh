#!/usr/bin/env bash
# Open an SSH tunnel from localhost:5432 to the private Lightsail Postgres, using the
# prism-backend instance as the bastion/proxy. Reads endpoints + creds from Terraform.
#
# Usage:  ./scripts/dev/db-tunnel.sh
# Then, in another shell, point the backend at the tunnel:
#   export PRISM_DATABASE_URL="$(./scripts/dev/db-tunnel.sh --print-url)"
#
# NOTE: this connects to the SAME production `prism` database — dev writes hit prod.
set -euo pipefail

TF_DIR="$(cd "$(dirname "$0")/../../infra/app" && pwd)"

ip=$(terraform -chdir="$TF_DIR" output -raw instance_ip)
db_ep=$(terraform -chdir="$TF_DIR" output -raw db_endpoint)
db_user=$(terraform -chdir="$TF_DIR" output -raw db_master_username)
db_pw=$(terraform -chdir="$TF_DIR" output -raw db_password)

if [ "${1:-}" = "--print-url" ]; then
  echo "postgresql://${db_user}:${db_pw}@localhost:5432/prism"
  exit 0
fi

key=$(mktemp)
trap 'rm -f "$key"' EXIT
terraform -chdir="$TF_DIR" output -raw lightsail_private_key > "$key"
chmod 600 "$key"

echo "Tunnelling localhost:5432 -> ${db_ep}:5432 via ubuntu@${ip}"
echo "Local DSN:  postgresql://${db_user}:***@localhost:5432/prism"
echo "Ctrl-C to close."
exec ssh -i "$key" -o StrictHostKeyChecking=no -N \
  -L "5432:${db_ep}:5432" "ubuntu@${ip}"

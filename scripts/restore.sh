#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 3 || "$3" != "--confirm-restore" ]]; then
  echo "Usage: bash scripts/restore.sh AGE_PRIVATE_KEY INPUT.dump.age --confirm-restore" >&2
  exit 2
fi
age -d -i "$1" "$2" |
  docker compose exec -T db sh -c 'pg_restore --clean --if-exists --no-owner --exit-on-error --single-transaction -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

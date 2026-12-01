#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 ]]; then
  echo "Usage: bash scripts/backup.sh AGE_RECIPIENT OUTPUT.dump.age" >&2
  exit 2
fi
if [[ -e "$2" ]]; then
  echo "Backup output already exists" >&2
  exit 2
fi
temporary="$(mktemp)"
trap 'rm -f -- "$temporary"' EXIT
docker compose exec -T db sh -c 'pg_dump -Fc --no-owner -U "$POSTGRES_USER" "$POSTGRES_DB"' |
  age -r "$1" -o "$temporary"
mv -- "$temporary" "$2"

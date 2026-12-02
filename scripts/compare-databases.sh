#!/usr/bin/env bash
# AI assistance: written by Sander Sirge with Claude Code (Anthropic, Dec 2026), then reviewed and run
# by the developer. See README.md#ai-usage.
#
# Compares the BELIEF tables in two PostgreSQL Services of one namespace: row count and an MD5 of every
# row's text, per table. Used before the backend moves from belief-db to cluster-postgresql-rw
# (docs/dev.md, "Database cluster"), to prove nothing was written after the import.
#
# Usage: scripts/compare-databases.sh [namespace] [old service] [new service]
# Needs kubectl access to the namespace and psql on the PATH (or PSQL=/path/to/psql). The password is
# read from the belief-db-app Secret into PGPASSWORD and never printed. Exits 1 if the tables differ.
set -euo pipefail

ns="${1:-ns-belief-staging}"
old="${2:-belief-db}"
new="${3:-cluster-postgresql-rw}"
psql="${PSQL:-psql}"

PGPASSWORD=$(kubectl get secret belief-db-app -n "$ns" -o jsonpath='{.data.password}' | base64 -d)
export PGPASSWORD

query="
SELECT 'users', count(*), md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM users t
UNION ALL SELECT 'user_sessions', count(*), md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM user_sessions t
UNION ALL SELECT 'posts', count(*), md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM posts t
UNION ALL SELECT 'votes', count(*), md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM votes t;"

tables() {
  local service="$1" port="$2" pf
  kubectl port-forward -n "$ns" "svc/$service" "$port:5432" >/dev/null 2>&1 &
  pf=$!
  sleep 4
  "$psql" -h 127.0.0.1 -p "$port" -U belief -d belief -At -c "$query"
  kill "$pf" 2>/dev/null || true
}

old_tables=$(tables "$old" 15432)
new_tables=$(tables "$new" 15433)
printf '%s:\n%s\n%s:\n%s\n' "$old" "$old_tables" "$new" "$new_tables"

if [ "$old_tables" = "$new_tables" ]; then
  echo "Same rows in all four tables."
else
  echo "The tables differ: something was written to $old after the import." >&2
  exit 1
fi

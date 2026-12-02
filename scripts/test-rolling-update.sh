#!/bin/sh
# AI assistance: created with GitHub Copilot by Georg Lumila; reviewed by the developer.
#
# Count failed public health requests during a backend rolling restart.
# Run only after both staging replicas are Ready and the shared uploads PVC is mounted.
set -eu

namespace=${1:-ns-belief-staging}
url=${2:-https://belief.kubernetes.devops.cs.ut.ee/api/health}
deployment=belief-be
tmpdir=$(mktemp -d)
stop_file="$tmpdir/stop"
results_file="$tmpdir/results"
monitor_pid=

cleanup() {
  : >"$stop_file"
  if [ -n "$monitor_pid" ]; then
    wait "$monitor_pid" 2>/dev/null || true
  fi
  rm -rf "$tmpdir"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

ready_replicas=$(kubectl get deployment "$deployment" -n "$namespace" \
  -o jsonpath='{.status.readyReplicas}')
if [ "${ready_replicas:-0}" -lt 2 ]; then
  echo "Expected at least two Ready backend replicas; found ${ready_replicas:-0}." >&2
  exit 1
fi

monitor_requests() {
  : >"$results_file"
  while [ ! -e "$stop_file" ]; do
    status=$(curl --silent --output /dev/null --write-out '%{http_code}' \
      --max-time 3 "$url" || true)
    printf '%s %s\n' "$(date -u +%FT%TZ)" "${status:-000}" >>"$results_file"
    sleep 0.25
  done
}

started_at=$(date -u +%FT%TZ)
monitor_requests &
monitor_pid=$!
kubectl rollout restart "deployment/$deployment" -n "$namespace"
kubectl rollout status "deployment/$deployment" -n "$namespace" --timeout=10m
: >"$stop_file"
wait "$monitor_pid"
monitor_pid=

total=$(wc -l <"$results_file" | tr -d ' ')
failed=$(awk '$2 != 200 { count++ } END { print count + 0 }' "$results_file")
finished_at=$(date -u +%FT%TZ)
printf 'Started: %s\nFinished: %s\nRequests: %s\nFailed requests: %s\n' \
  "$started_at" "$finished_at" "$total" "$failed"
if [ "$failed" -ne 0 ]; then
  echo "Non-200 samples:" >&2
  awk '$2 != 200' "$results_file" >&2
  exit 1
fi

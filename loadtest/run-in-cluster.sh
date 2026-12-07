#!/usr/bin/env bash
# AI assistance: written by Sander Sirge with Claude Code (Anthropic, Dec 2026), then reviewed and
# tested by the developer. See README.md#ai-usage.
#
# Runs one k6 script as a Job in ns-belief-staging (loadtest/k8s/k6-job.yaml) and saves its log.
#
#   bash loadtest/run-in-cluster.sh spike.js            # against staging
#   bash loadtest/run-in-cluster.sh spike.js --prod     # against production, still from staging
#   bash loadtest/run-in-cluster.sh spike.js --smoke    # the 15-second SMOKE=1 check
#
# Run from the repository root with kubectl pointing at the cluster. The log goes to
# $K6_OUT (default ~/belief-loadtest)/<job>.log before the Job's one-hour TTL removes it.
set -euo pipefail

NAMESPACE=ns-belief-staging
STAGING_URL=https://belief.kubernetes.devops.cs.ut.ee
PROD_URL=https://belief-prod.kubernetes.devops.cs.ut.ee

usage() {
  echo "usage: $0 <script.js> [--prod] [--smoke]" >&2
  exit 2
}

[ $# -ge 1 ] || usage
script=$1
shift
[ -f "loadtest/$script" ] || { echo "no such script: loadtest/$script" >&2; exit 2; }

target=staging
base_url=$STAGING_URL
smoke=0
for arg in "$@"; do
  case $arg in
    --prod) target=prod; base_url=$PROD_URL ;;
    --smoke) smoke=1 ;;
    *) usage ;;
  esac
done

out_dir=${K6_OUT:-$HOME/belief-loadtest}
mkdir -p "$out_dir"

# The course allows one run at a time per team.
running=$(kubectl get jobs -n "$NAMESPACE" -l app=k6 \
  -o jsonpath='{range .items[?(@.status.active)]}{.metadata.name}{" "}{end}')
if [ -n "$running" ]; then
  echo "a k6 Job is still running: $running" >&2
  exit 1
fi

# All scripts go in one ConfigMap, because each imports lib.js. Only the *.js files, so nothing else
# that might land in loadtest/ (an .env file, a saved log) is ever copied into the cluster.
from_files=()
for f in loadtest/*.js; do from_files+=("--from-file=$f"); done
kubectl create configmap k6-scripts -n "$NAMESPACE" "${from_files[@]}" \
  --dry-run=client -o yaml | kubectl apply -f -

name="k6-${script%.js}-$target-$(date -u +%H%M%S)"
[ "$smoke" = 1 ] && name="$name-smoke"
sed -e "s|__NAME__|$name|" -e "s|__SCRIPT__|$script|" -e "s|__BASE_URL__|$base_url|" \
  -e "s|__SMOKE__|$smoke|" loadtest/k8s/k6-job.yaml | kubectl create -n "$NAMESPACE" -f -

log="$out_dir/$name.log"
echo "Following $name; log in $log"
kubectl logs -n "$NAMESPACE" -f "job/$name" --pod-running-timeout=3m | tee "$log"

# k6 exits with 99 when a threshold is crossed, so a failed Job can still be a finished run.
kubectl get job -n "$NAMESPACE" "$name"
pod=$(kubectl get pods -n "$NAMESPACE" -l "job-name=$name" -o jsonpath='{.items[0].metadata.name}')
echo "k6 pod: $pod (check its CPU and throttling, docs/dev.md)"

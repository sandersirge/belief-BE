#!/bin/sh
# AI assistance: written with Claude Code (Anthropic, Oct 2026) and reviewed and run by the
# developer. See README.md#ai-usage.
#
# Fails the pipeline when a secret appears in the log of any finished job of
# the current pipeline. Logs are read through the GitLab API exactly as they
# are displayed, so masked CI variables show as [MASKED] and do not trigger
# it; only a value printed unmasked does. Runs in the gitleaks image (Alpine).
set -eu

: "${LOG_SCAN_TOKEN:?Set the masked, hidden LOG_SCAN_TOKEN variable (project access token, read_api, Reporter)}"

apk add --no-cache curl jq >/dev/null

api="$CI_API_V4_URL/projects/$CI_PROJECT_ID"
logs=job-logs
mkdir -p "$logs"
: >jobs.txt

# GET an API path into a file; on failure name the request and the likely cause.
api_get() {
  status=$(curl -sSg -o "$2" -w '%{http_code}' --header "PRIVATE-TOKEN: $LOG_SCAN_TOKEN" "$api$1") || status=000
  if [ "$status" != 200 ]; then
    echo "GitLab API returned HTTP $status for GET /projects/$CI_PROJECT_ID$1" >&2
    case "$status" in
      401) echo "LOG_SCAN_TOKEN is invalid, revoked or expired." >&2 ;;
      403) echo "LOG_SCAN_TOKEN lacks the read_api scope." >&2 ;;
      404) echo "LOG_SCAN_TOKEN cannot see project $CI_PROJECT_ID ($CI_PROJECT_PATH): create it in this project with role Reporter or higher." >&2 ;;
    esac
    exit 1
  fi
}

page=1
while :; do
  api_get "/pipelines/$CI_PIPELINE_ID/jobs?per_page=100&page=$page&scope[]=success&scope[]=failed&scope[]=canceled" page.json
  jq -r '.[] | "\(.id) \(.name)"' page.json >>jobs.txt
  [ "$(jq length page.json)" -lt 100 ] && break
  page=$((page + 1))
done

count=0
while read -r id name; do
  [ "$id" = "$CI_JOB_ID" ] && continue
  api_get "/jobs/$id/trace" "$logs/$id.log"
  echo "fetched log of job $id ($name)"
  count=$((count + 1))
done <jobs.txt

echo "scanning $count job logs for secrets"
gitleaks dir --no-banner --redact --verbose --exit-code 1 "$logs"

#!/bin/sh
# AI assistance: written by Sander Sirge with Claude Code (Anthropic, Nov 2026), then reviewed and run
# by the developer. The timeout and the managed-fields cleanup (Dec 2026) by Sander Sirge with
# GitHub Copilot (Claude Opus 5.5). See README.md#ai-usage.
#
# Deploys the belief-be chart to one environment with the image this pipeline built, and waits until the
# pods are ready. Usage: sh scripts/helm-deploy.sh <staging|prod>
#
# Needs the environment's protected CI/CD variables (docs/dev.md#containers-and-kubernetes):
#   KUBECONFIG            File variable: that namespace's cicd-serviceaccount kubeconfig
#   K8S_POSTGRES_PASSWORD masked: the database owner's password; the chart builds DATABASE_URL from it
set -eu

env="$1"
namespace="ns-belief-$env"
chart=helm/belief-be

: "${KUBECONFIG:?Set KUBECONFIG as a protected GitLab File variable}"
: "${K8S_POSTGRES_PASSWORD:?Set the protected, masked K8S_POSTGRES_PASSWORD variable}"

# Secrets stay outside the chart, so their values never enter Helm's release history.
# belief-secrets: the password the staging import used to reach the old database (cnpg.import).
kubectl create secret generic belief-secrets -n "$namespace" \
  --from-literal=POSTGRES_PASSWORD="$K8S_POSTGRES_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
# The CloudNativePG cluster's owner credentials (cnpg.appSecret): the operator reads them when it creates
# the database, and the backend builds DATABASE_URL from the password. The user name matches
# database.user in the chart.
kubectl create secret generic belief-db-app -n "$namespace" --type=kubernetes.io/basic-auth \
  --from-literal=username=belief \
  --from-literal=password="$K8S_POSTGRES_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
# Only a hash reaches the chart: a changed value changes the pod template, so the backend restarts.
secret_checksum=$(printf '%s\n' "$K8S_POSTGRES_PASSWORD" | sha256sum | cut -d' ' -f1)

# The backend Deployment was first created with kubectl apply, whose field manager still co-owns fields
# the chart has since dropped (DATABASE_URL's old valueFrom). Server-side apply removes a dropped field
# only when Helm is its sole owner, so forget kubectl's ownership; Helm then removes what it no longer sets.
# One entry per patch; the test op makes the patch fail rather than remove another manager's entry.
for _ in 1 2 3; do
  csa_index=$(kubectl get deployment belief-be -n "$namespace" --ignore-not-found --show-managed-fields \
    -o jsonpath='{range .metadata.managedFields[*]}{.manager}{"\n"}{end}' |
    grep -n -x kubectl-client-side-apply | head -n1 | cut -d: -f1 || true)
  [ -n "$csa_index" ] || break
  csa_path="/metadata/managedFields/$((csa_index - 1))"
  kubectl patch deployment belief-be -n "$namespace" --type=json -p "[
    {\"op\":\"test\",\"path\":\"$csa_path/manager\",\"value\":\"kubectl-client-side-apply\"},
    {\"op\":\"remove\",\"path\":\"$csa_path\"}]"
done

# The first Helm deploy into a namespace adopts the objects kubectl created before (--take-ownership).
# If that first install failed, --rollback-on-failure would uninstall the release and delete the adopted
# objects, so automatic rollback is used only once a release exists, and adoption only before that.
if helm status belief-be -n "$namespace" >/dev/null 2>&1; then
  release_options=--rollback-on-failure
else
  release_options=--take-ownership
  echo "No belief-be release in $namespace yet: first install, adopting the existing objects"
fi

# --force-conflicts: fields earlier set by kubectl (the image, for one) are taken over by Helm.
# --timeout 5m: a normal rollout takes 1-2 minutes, and a release that never gets ready is rolled back after
# 5. Helm cannot tell slow from never, so creating a new CloudNativePG cluster (the first import took more
# than 5 minutes, BE !61) needs a longer timeout for that one deploy.
# shellcheck disable=SC2086
helm upgrade --install belief-be "$chart" \
  -f "$chart/values-$env.yaml" \
  --namespace "$namespace" \
  --set image.tag="$CI_COMMIT_SHORT_SHA" \
  --set secretChecksum="$secret_checksum" \
  --set-string deployedAt="$(date -u +%s)" \
  --set-string commitTimestamp="${CI_COMMIT_TIMESTAMP:-}" \
  --server-side=true \
  --force-conflicts \
  $release_options \
  --wait \
  --timeout 5m

helm history belief-be -n "$namespace" --max 5

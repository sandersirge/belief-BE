#!/bin/sh
# AI assistance: written by Sander Sirge with Claude Code (Anthropic, Nov 2026), then reviewed and run
# by the developer. See README.md#ai-usage.
#
# Deploys the belief-be chart to one environment with the image this pipeline built, and waits until the
# pods are ready. Usage: sh scripts/helm-deploy.sh <staging|prod>
#
# Needs the environment's protected CI/CD variables (docs/dev.md#containers-and-kubernetes):
#   KUBECONFIG            File variable: that namespace's cicd-serviceaccount kubeconfig
#   K8S_POSTGRES_PASSWORD masked: the database password
#   K8S_DATABASE_URL      masked: the backend's postgresql:// connection string
set -eu

env="$1"
namespace="ns-belief-$env"
chart=helm/belief-be

: "${KUBECONFIG:?Set KUBECONFIG as a protected GitLab File variable}"
: "${K8S_POSTGRES_PASSWORD:?Set the protected, masked K8S_POSTGRES_PASSWORD variable}"
: "${K8S_DATABASE_URL:?Set the protected, masked K8S_DATABASE_URL variable}"

# The Secret stays outside the chart, so its values never enter Helm's release history.
kubectl create secret generic belief-secrets -n "$namespace" \
  --from-literal=POSTGRES_PASSWORD="$K8S_POSTGRES_PASSWORD" \
  --from-literal=DATABASE_URL="$K8S_DATABASE_URL" \
  --dry-run=client -o yaml | kubectl apply -f -
# The CloudNativePG cluster's owner credentials (cnpg.appSecret), from the same variable. The operator
# reads them when it creates the database; the user name matches database.user in the chart.
kubectl create secret generic belief-db-app -n "$namespace" --type=kubernetes.io/basic-auth \
  --from-literal=username=belief \
  --from-literal=password="$K8S_POSTGRES_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
# Only a hash reaches the chart: a changed value changes the pod template, so the backend restarts.
secret_checksum=$(printf '%s\n%s\n' "$K8S_POSTGRES_PASSWORD" "$K8S_DATABASE_URL" | sha256sum | cut -d' ' -f1)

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
# shellcheck disable=SC2086
helm upgrade --install belief-be "$chart" \
  -f "$chart/values-$env.yaml" \
  --namespace "$namespace" \
  --set image.tag="$CI_COMMIT_SHORT_SHA" \
  --set secretChecksum="$secret_checksum" \
  --server-side=true \
  --force-conflicts \
  $release_options \
  --wait \
  --timeout 15m

helm history belief-be -n "$namespace" --max 5

#!/bin/sh
# AI assistance: written by Sander Sirge with Claude Code (Anthropic, Nov 2026), then reviewed and run
# by the developer. See README.md#ai-usage.
#
# Lints and validates the belief-be chart as rendered for each environment, and fails on any problem:
#   helm lint --strict  chart structure, required values, template errors (warnings fail too)
#   kubeconform         every rendered object against the Kubernetes JSON schemas (typos, wrong fields)
#   pluto               apiVersions that are deprecated or removed in the cluster's Kubernetes version
# The rendered manifests are kept in rendered/ as job artifacts.
set -eu

chart=helm/belief-be
out="${CI_PROJECT_DIR:-.}/rendered"
mkdir -p "$out"

for env in staging prod; do
  echo "== $env"
  helm lint "$chart" -f "$chart/values-$env.yaml" --set image.tag=validate --strict
  helm template belief-be "$chart" -f "$chart/values-$env.yaml" --set image.tag=validate \
    --namespace "ns-belief-$env" >"$out/$env.yaml"
  # The second schema location covers custom resources such as CloudNativePG's Cluster (week 13, H8).
  kubeconform -strict -summary \
    -schema-location default \
    -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json' \
    "$out/$env.yaml"
  pluto detect "$out/$env.yaml" --target-versions "k8s=${KUBERNETES_VERSION}" --output wide
done

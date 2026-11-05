#!/bin/sh
# AI assistance: written by Sander Sirge with Claude Code (Anthropic, Nov 2026), then reviewed and
# tested by the developer. See README.md#ai-usage.
#
# Remembers the last image that passed the smoke tests and goes back to it. The record is a ConfigMap
# rather than a file in Git, so the pipeline needs no permission to push to main.
#
#   mark-stable  Record the running image as stable, keeping the one before it as previous.
#   restore      Return to the stable image, after a failed rollout or failed smoke tests.
#   rollback     Return to the previous image, when a stable version turns out to be broken.
#
# Usage: K8S_NAMESPACE=... K8S_APP=... K8S_CONTAINER=... sh scripts/k8s-release.sh <command>
set -eu

: "${K8S_NAMESPACE:?Set K8S_NAMESPACE}"
: "${K8S_APP:?Set K8S_APP}"
: "${K8S_CONTAINER:?Set K8S_CONTAINER}"

record="$K8S_APP-release"

read_record() {
  kubectl get configmap "$record" -n "$K8S_NAMESPACE" -o "jsonpath={.data.$1}" 2>/dev/null || true
}

save_record() {
  kubectl create configmap "$record" -n "$K8S_NAMESPACE" \
    --from-literal=stable="$1" --from-literal=previous="$2" \
    --dry-run=client -o yaml | kubectl apply -f -
}

wait_for_rollout() {
  kubectl rollout status "deployment/$K8S_APP" -n "$K8S_NAMESPACE" --timeout=180s
}

switch_to() {
  echo "Switching $K8S_APP to $1"
  kubectl set image "deployment/$K8S_APP" -n "$K8S_NAMESPACE" "$K8S_CONTAINER=$1"
  wait_for_rollout
}

case "${1:-}" in
  mark-stable)
    current=$(kubectl get deployment "$K8S_APP" -n "$K8S_NAMESPACE" \
      -o jsonpath='{.spec.template.spec.containers[0].image}')
    stable=$(read_record stable)
    if [ "$current" != "$stable" ]; then
      save_record "$current" "$stable"
    fi
    echo "Stable image of $K8S_APP: $current"
    ;;
  restore)
    stable=$(read_record stable)
    if [ -n "$stable" ]; then
      switch_to "$stable"
    else
      echo "No stable image recorded yet, so undoing the last rollout instead"
      kubectl rollout undo "deployment/$K8S_APP" -n "$K8S_NAMESPACE"
      wait_for_rollout
    fi
    ;;
  rollback)
    previous=$(read_record previous)
    if [ -z "$previous" ]; then
      echo "No previous image recorded for $K8S_APP" >&2
      exit 1
    fi
    switch_to "$previous"
    save_record "$previous" ""
    ;;
  *)
    echo "Usage: k8s-release.sh mark-stable|restore|rollback" >&2
    exit 2
    ;;
esac

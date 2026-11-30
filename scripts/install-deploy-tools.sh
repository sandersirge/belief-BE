#!/bin/sh
# AI assistance: written by Sander Sirge with Claude Code (Anthropic, Nov 2026), then reviewed and run
# by the developer. See README.md#ai-usage.
#
# Installs pinned deploy tools into $CI_PROJECT_DIR/.tools/bin, refusing any download whose SHA-256 does
# not match the published checksum. Versions and checksums are CI variables in .gitlab-ci.yml
# (.deploy-tools). Usage: sh scripts/install-deploy-tools.sh helm [kubeconform] [pluto]
set -eu

tools_dir="${CI_PROJECT_DIR:-.}/.tools"
mkdir -p "$tools_dir/bin" "$tools_dir/download"
command -v curl >/dev/null 2>&1 || apk add --no-cache curl >/dev/null

# fetch <url> <sha256> <file name>: download into $tools_dir/download and verify the checksum.
fetch() {
  curl -fsSL --retry 3 -o "$tools_dir/download/$3" "$1"
  echo "$2  $tools_dir/download/$3" | sha256sum -c -
}

for tool in "$@"; do
  case "$tool" in
    helm)
      fetch "https://get.helm.sh/helm-${HELM_VERSION}-linux-amd64.tar.gz" "$HELM_SHA256" helm.tar.gz
      tar -xzf "$tools_dir/download/helm.tar.gz" -C "$tools_dir/download" linux-amd64/helm
      mv "$tools_dir/download/linux-amd64/helm" "$tools_dir/bin/helm"
      ;;
    kubeconform)
      fetch "https://github.com/yannh/kubeconform/releases/download/${KUBECONFORM_VERSION}/kubeconform-linux-amd64.tar.gz" \
        "$KUBECONFORM_SHA256" kubeconform.tar.gz
      tar -xzf "$tools_dir/download/kubeconform.tar.gz" -C "$tools_dir/bin" kubeconform
      ;;
    pluto)
      fetch "https://github.com/FairwindsOps/pluto/releases/download/v${PLUTO_VERSION}/pluto_${PLUTO_VERSION}_linux_amd64.tar.gz" \
        "$PLUTO_SHA256" pluto.tar.gz
      tar -xzf "$tools_dir/download/pluto.tar.gz" -C "$tools_dir/bin" pluto
      ;;
    *)
      echo "Unknown tool: $tool" >&2
      exit 1
      ;;
  esac
done
chmod +x "$tools_dir"/bin/*

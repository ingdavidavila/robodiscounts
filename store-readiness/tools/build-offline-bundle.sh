#!/usr/bin/env bash
# Build a folder you can copy to a machine with no network and no package index.
# Run on any machine that has Python 3.10+ and can `pip install build` once.
#   bash tools/build-offline-bundle.sh            -> dist/storecheck-offline-<version>/ and .tar.gz
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
# a leftover build/ folder from an earlier pip run would shadow the `build` package
rm -rf build ./*.egg-info
version=$("$PYTHON" -c 'import re;print(re.search(r"__version__ = \"(.+?)\"",open("storecheck/__init__.py").read()).group(1))')
out="dist/storecheck-offline-$version"
rm -rf "$out" && mkdir -p "$out"
"$PYTHON" -m build --wheel --outdir "$out" . >/dev/null
cp README.md OFFLINE.md HANDOVER.md "$out"/
( cd "$out" && sha256sum *.whl > SHA256SUMS )
tar -czf "$out.tar.gz" -C dist "storecheck-offline-$version"
echo "Built $out and $out.tar.gz"
echo "On the target machine:  pip install --no-index --no-deps storecheck-$version-py3-none-any.whl"

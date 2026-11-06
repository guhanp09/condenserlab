#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec docker run --rm -i --label "condenserlab.run=${CONDENSERLAB_RUN_LABEL:-workflow}" --memory=6g --cpus=4 \
  -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 \
  -v "$root:/work" -w /work --entrypoint /bin/bash condenserlab:bookworm \
  -c 'export WM_PROJECT_VERSION=v1912 WM_PROJECT_DIR=/usr/share/openfoam FOAM_ETC=/usr/share/openfoam/etc; exec "$@"' condenserlab "$@"

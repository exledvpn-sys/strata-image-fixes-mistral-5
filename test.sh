#!/usr/bin/env bash
# Run against a patched Strata checkout without loading a model.
set -euo pipefail

if [[ $# != 1 ]]; then
    echo "Usage: $0 /path/to/patched/Strata" >&2
    exit 2
fi
root=$(cd -- "$(dirname -- "$0")" && pwd)
strata=$(cd -- "$1" && pwd)
ncx="$strata/engine/src/nemochonk/ncx"
if [[ ! -f "$ncx/ncx_image_cache.hpp" || ! -f "$strata/terminal/serve/server.py" ]]; then
    echo "Apply both patches before running the tests." >&2
    exit 2
fi

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$root"
PYTHONPATH="$strata/terminal:$strata/terminal/tools" \
    "${PYTHON:-python3}" -B -m unittest discover -s tests -p 'test_*.py' -v
"${CXX:-c++}" -std=c++17 -Wall -Wextra -O2 -I "$ncx" \
    tests/cache_test.cpp -lcrypto -o "$tmp/cache_test"
"$tmp/cache_test"

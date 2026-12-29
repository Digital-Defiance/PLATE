#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT/web"
cp dist/plate_svg-0.1.0-py3-none-any.whl /tmp/
npm run build
cp /tmp/plate_svg-0.1.0-py3-none-any.whl dist/
ls -l dist/*.whl
python3 -m http.server 8765 --directory dist

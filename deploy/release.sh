#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
test -f .env
gh secret set APP_DOTENV < .env
if [ $# -gt 0 ]; then
  gh workflow run cd.yml --ref "$(git rev-parse --abbrev-ref HEAD)" -f "image_tag=$1"
else
  gh workflow run cd.yml --ref "$(git rev-parse --abbrev-ref HEAD)"
fi

#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
test -f .env
gh secret set APP_DOTENV < .env
gh workflow run cd.yml --ref "$(git rev-parse --abbrev-ref HEAD)"

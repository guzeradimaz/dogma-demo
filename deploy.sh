#!/usr/bin/env bash
# Deploys public/ to https://guzerchuk.site/demo/dogma/
exec "$(dirname "$0")/../deploy.sh" dogma "$@"

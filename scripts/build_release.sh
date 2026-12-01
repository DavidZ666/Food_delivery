#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
platform=linux/amd64

for service in backend frontend; do
    docker buildx build --platform "$platform" --load \
        --file "docker/$service/Dockerfile" --tag "bytebites-$service:m3" .
done

mkdir -p dist
for service in backend frontend; do
    docker save --platform "$platform" --output "dist/$service-m3.tar" "bytebites-$service:m3"
done

shasum -a 256 dist/backend-m3.tar dist/frontend-m3.tar

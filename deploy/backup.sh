#!/bin/sh
set -eu
umask 077
mkdir -p backups
file="backups/gateway-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose exec -T db pg_dump -U gateway -d gateway -Fc > "$file"
echo "Backup written to $file. Copy to encrypted off-host storage; back up ENCRYPTION_KEY separately."

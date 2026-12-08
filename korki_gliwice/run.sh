#!/command/with-contenv bashio
# shellcheck shell=bash
set -e
bashio::log.info "Start kolektora Korki Gliwice"
cd /app
exec /opt/venv/bin/python -m app.collector --addon

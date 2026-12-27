#!/bin/bash
# Container entrypoint. Only /tmp/ocean needs to be writable, so the image also runs
# under an arbitrary UID (OpenShift) or with a read-only root filesystem.
set -e

export HOME="${HOME:-/tmp/ocean}"
mkdir -p /tmp/ocean/streaming /tmp/ocean/.config

# Trust CA certificates mounted at runtime, such as a corporate proxy's.
ca_bundle=/tmp/ocean/ca-bundle.crt
{
    cat /etc/ssl/certs/ca-certificates.crt
    find -L /usr/local/share/ca-certificates -type f \( -name '*.crt' -o -name '*.pem' \) -exec awk 1 {} +
} > "$ca_bundle"
export SSL_CERT_FILE="$ca_bundle" REQUESTS_CA_BUNDLE="$ca_bundle" CURL_CA_BUNDLE="$ca_bundle"

exec ocean sail

#!/bin/sh
# Run by the nginx image's entrypoint before nginx starts.
# Uses the certificate mounted at /etc/nginx/certs (fullchain.pem and privkey.pem, for example
# from Let's Encrypt). Without one, it makes a self-signed certificate so nginx can still start:
# fine for development and tests, not for production (browsers warn about it).
set -eu

src=/etc/nginx/certs
dst=/run/nginx-certs
mkdir -p "$dst"

if [ -s "$src/fullchain.pem" ] && [ -s "$src/privkey.pem" ]; then
    ln -sf "$src/fullchain.pem" "$dst/fullchain.pem"
    ln -sf "$src/privkey.pem" "$dst/privkey.pem"
    echo "$0: using the certificate in $src"
else
    rm -f "$dst/fullchain.pem" "$dst/privkey.pem"
    openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
        -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
        -keyout "$dst/privkey.pem" -out "$dst/fullchain.pem" 2>/dev/null
    echo "$0: WARNING: no certificate in $src, using a self-signed one for localhost (not for production)"
fi

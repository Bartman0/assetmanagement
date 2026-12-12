#!/usr/bin/env sh
# Create throwaway certificates for the local MQTT test broker.
#
# Mirrors Practica's setup: a private CA (trust anchor), a server certificate,
# and client certificates with EC keys. Two clients:
#   sim-publisher  the simulator; may publish under t/post1/prac1/#
#   ams-reader     our side (future mqtt-ingest, MQTTX); may only subscribe
#
# The output in mqtt-sim/certs/ is gitignored. These keys protect nothing:
# they are world-readable so containers running as another user can read them.
#
# Usage: mqtt-sim/make-certs.sh [--force]
set -eu

DIR="$(cd "$(dirname "$0")" && pwd)/certs"
DAYS=730

if [ -f "$DIR/ca.crt" ] && [ "${1:-}" != "--force" ]; then
    echo "Certificates already exist in $DIR (use --force to recreate)."
    exit 0
fi

mkdir -p "$DIR"
cd "$DIR"
rm -f ./*.crt ./*.key ./*.csr ./*.ext ./*.srl

newkey() {
    openssl ecparam -name prime256v1 -genkey -noout -out "$1.key"
}

# Certificate authority (the trust anchor)
newkey ca
cat > ca.ext <<'EOF'
basicConstraints = critical, CA:TRUE
keyUsage = critical, keyCertSign, cRLSign
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid
EOF
openssl req -new -key ca.key -subj "/O=AMS test/CN=AMS test MQTT CA" -out ca.csr
openssl x509 -req -in ca.csr -signkey ca.key -days "$DAYS" -sha256 -extfile ca.ext -out ca.crt

sign() { # name, extension file
    openssl req -new -key "$1.key" -subj "/O=AMS test/CN=$1" -out "$1.csr"
    openssl x509 -req -in "$1.csr" -CA ca.crt -CAkey ca.key -CAcreateserial \
        -days "$DAYS" -sha256 -extfile "$2" -out "$1.crt"
}

# Broker certificate: valid for the compose service name and for the host
newkey server
cat > server.ext <<'EOF'
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature, keyAgreement
extendedKeyUsage = serverAuth
subjectAltName = DNS:mosquitto, DNS:localhost, IP:127.0.0.1
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
EOF
sign server server.ext

# Client certificates; the broker uses the CN as the username for the ACL
cat > client.ext <<'EOF'
basicConstraints = critical, CA:FALSE
keyUsage = critical, digitalSignature, keyAgreement
extendedKeyUsage = clientAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
EOF
for client in sim-publisher ams-reader; do
    newkey "$client"
    sign "$client" client.ext
done

rm -f ./*.csr ./*.ext ./*.srl
chmod 644 ./*.crt ./*.key
echo "Created test certificates in $DIR:"
ls -1 "$DIR"

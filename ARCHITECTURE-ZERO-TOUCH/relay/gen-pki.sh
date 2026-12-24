#!/usr/bin/env bash
# Génère une PKI de test : CA, serveur, un appareil (agent), un opérateur (client).
# Usage : ./gen-pki.sh [dossier]   (défaut : ./pki)
set -euo pipefail
# Git Bash convertirait les /CN=… en chemins Windows
export MSYS_NO_PATHCONV=1

DIR="${1:-pki}"
rm -rf "$DIR" && mkdir -p "$DIR" && cd "$DIR"

openssl req -x509 -newkey rsa:4096 -nodes -days 3650 \
  -keyout ca.key -out ca.pem -subj "/CN=relais-test-ca" \
  -addext "basicConstraints=critical,CA:TRUE" >/dev/null 2>&1

# Un sous-dossier par identité (le « : » des CN est interdit sous Windows)
mk_pair() {
  mkdir -p "$1"
  openssl req -newkey rsa:2048 -nodes -keyout "$1/key.pem" -out "$1/cert.csr" \
    -subj "/CN=$2" >/dev/null 2>&1
  openssl x509 -req -in "$1/cert.csr" -CA ca.pem -CAkey ca.key -CAcreateserial \
    -out "$1/cert.pem" -days 3650 -sha256 >/dev/null 2>&1
  rm -f "$1/cert.csr"
}

# serveur : SAN indispensable, l'hôte doit être vérifiable
openssl req -newkey rsa:2048 -nodes -keyout server.key -out server.csr \
  -subj "/CN=localhost" >/dev/null 2>&1
printf 'subjectAltName=DNS:localhost,IP:127.0.0.1\n' > san.ext
openssl x509 -req -in server.csr -CA ca.pem -CAkey ca.key -CAcreateserial \
  -out server.pem -days 3650 -sha256 -extfile san.ext >/dev/null 2>&1
rm -f server.csr san.ext

mk_pair agent_dev1    "agent:dev1"
mk_pair client_laptop "client:laptop"

# paquet à pousser sur le téléphone, au format attendu par l'agent
openssl pkcs12 -export -out agent_dev1/client.p12 \
  -inkey agent_dev1/key.pem -in agent_dev1/cert.pem \
  -passout pass:changeit >/dev/null 2>&1

echo "PKI prête dans $DIR"

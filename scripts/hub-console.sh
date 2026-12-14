#!/usr/bin/env bash
# Hub SSH console login. Usage:
#   scripts/hub-console.sh           # interactive console
#   scripts/hub-console.sh "uptime"  # single command (args forwarded to ssh)
set -euo pipefail
DOCKER=(docker); docker info >/dev/null 2>&1 || DOCKER=(sudo docker)
PASS="$("${DOCKER[@]}" exec starconflict-server cat /logs/.hub_ssh_passwd 2>/dev/null || true)"
if [[ -z "$PASS" ]]; then
  echo "Password not created yet (is the server running?). Set SSH_PASSWD in .env to choose one." >&2
  exit 1
fi
# Hub's SSH is 2015-era: explicit legacy algorithms for modern clients.
SSH_OPTS=(-p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null
  -o KexAlgorithms=+diffie-hellman-group1-sha1 -o HostKeyAlgorithms=+ssh-rsa
  -o Ciphers=+aes128-cbc -o MACs=+hmac-sha1)
# The old server sometimes negotiates a DH key with <512 significant bits,
# which modern clients reject ("key bits do not match") — just retry.
if command -v sshpass >/dev/null 2>&1; then
  for i in 1 2 3 4; do
    if sshpass -p "$PASS" ssh "${SSH_OPTS[@]}" hub@127.0.0.1 "$@"; then
      exit 0
    fi
    sleep 1
  done
  exec sshpass -p "$PASS" ssh "${SSH_OPTS[@]}" hub@127.0.0.1 "$@"
else
  echo "Hub console password: $PASS  (install sshpass to log in automatically)"
  for i in 1 2 3 4; do
    if ssh "${SSH_OPTS[@]}" hub@127.0.0.1 "$@"; then
      exit 0
    fi
    sleep 1
  done
  exec ssh "${SSH_OPTS[@]}" hub@127.0.0.1 "$@"
fi

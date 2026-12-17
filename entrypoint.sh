#!/usr/bin/env bash
set -euo pipefail

SC_ROOT="${SC_ROOT:-/opt/sc}"
CLOUD_DIR="$SC_ROOT/cloud"
HUB_EXE="$CLOUD_DIR/Hub.exe"
CLOUD_XML="$CLOUD_DIR/data/cloud.xml"
COMMON_LOCAL_CFG="$CLOUD_DIR/data/common_local.cfg"

SERVER_HOST="${SERVER_HOST:-127.0.0.1}"
SERVER_PORT="${SERVER_PORT:-3850}"
MONGO_HOST="${MONGO_HOST:-mongo}"
MONGO_PORT="${MONGO_PORT:-27017}"
REDIS_HOST="${REDIS_HOST:-redis}"
REDIS_PORT="${REDIS_PORT:-6379}"
SSH_PORT_HUB="${SSH_PORT_HUB:-2222}"
SSH_PASSWD="${SSH_PASSWD:-}"
SSH_PASSWD_FILE="/logs/.hub_ssh_passwd"
HUB_LOCAL_CFG="$CLOUD_DIR/data/hub_local.cfg"
HUB_LOG="/logs/hub.log"

mkdir -p /logs

echo "[sc] WINEPREFIX=$WINEPREFIX WINEARCH=$WINEARCH"
echo "[sc] server=$SERVER_HOST:$SERVER_PORT mongo=$MONGO_HOST:$MONGO_PORT redis=$REDIS_HOST:$REDIS_PORT"

if [[ ! -f "$HUB_EXE" ]]; then
  echo "[sc][FATAL] $HUB_EXE not found. Run ./sc.sh download (or set GAME_DIR in .env to your Steam 'star conflict' folder)." >&2
  exit 1
fi

# Binary patches are tied to specific game builds. If one does not match the
# build in GAME_DIR, warn and keep going instead of crash-looping the container.
run_patch() {
  local name="$1"; shift
  echo "[sc] patch $name (if needed)..."
  if ! python3 "$@"; then
    echo "[sc][WARN] patch $name does not match this game build; continuing without it." >&2
  fi
}

run_patch addr-assert /opt/entry/patch-addr-assert.py "$CLOUD_DIR"

if [[ "${PATCH_SECURITY:-0}" == "1" ]]; then
  run_patch security-check /opt/entry/patch-security-check.py "$CLOUD_DIR"
else
  echo "[sc] PATCH_SECURITY=0: security-check skipped"
fi

run_patch ssh-keycheck /opt/entry/patch-ssh-check.py "$CLOUD_DIR"
run_patch node-check /opt/entry/patch-node-check.py "$CLOUD_DIR"

if [[ ! -f "$WINEPREFIX/system.reg" ]]; then
  echo "[sc] init wine prefix..."
  wineboot --init >/dev/null 2>&1 || true
fi

if [[ -f "$CLOUD_XML" ]]; then
  echo "[sc] patch cloud.xml Node address -> ${SERVER_HOST}:${SERVER_PORT}"
  SERVER_HOST="$SERVER_HOST" SERVER_PORT="$SERVER_PORT" CLOUD_XML="$CLOUD_XML" python3 - <<'EOF'
import os, re
p = os.environ["CLOUD_XML"]
with open(p, encoding="utf-8") as f:
    s = f.read()
new = f'address="{os.environ["SERVER_HOST"]}:{os.environ["SERVER_PORT"]}"'
s2, n = re.subn(r'address="[^"]*:\d+"', new, s, count=1)
if n == 0:
    s2, n = re.subn(r'<Node\b', f'<Node address="{os.environ["SERVER_HOST"]}:{os.environ["SERVER_PORT"]}"', s, count=1)
with open(p, "w", encoding="utf-8") as f:
    f.write(s2)
print(f"cloud.xml patched: {n} replacement(s)")
EOF
else
  echo "[sc][WARN] нет $CLOUD_XML" >&2
fi

cat > "$COMMON_LOCAL_CFG" <<EOF
set db_mongoHosts "${MONGO_HOST}:${MONGO_PORT}"
set db_redisHost "${REDIS_HOST}:${REDIS_PORT}|connpool=5"
EOF
echo "[sc] wrote $COMMON_LOCAL_CFG"

if [[ -n "$SSH_PASSWD" ]]; then
  echo -n "$SSH_PASSWD" > "$SSH_PASSWD_FILE"
  chmod 600 "$SSH_PASSWD_FILE"
elif [[ -f "$SSH_PASSWD_FILE" ]]; then
  SSH_PASSWD="$(cat "$SSH_PASSWD_FILE")"
else
  SSH_PASSWD="$(python3 -c 'import secrets, string; print("".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(16)))')"
  echo -n "$SSH_PASSWD" > "$SSH_PASSWD_FILE"
  chmod 600 "$SSH_PASSWD_FILE"
fi
cat > "$HUB_LOCAL_CFG" <<EOF
set ssh_port "${SSH_PORT_HUB}"
set ssh_passwd "${SSH_PASSWD}"
set ssh_privateKeyFile "Z:\\logs\\ssh_host_rsa"
set ssh_publicKeyFile "Z:\\logs\\ssh_host_rsa.pub"
EOF
echo "[sc] Hub SSH console on port ${SSH_PORT_HUB}, passwd in $SSH_PASSWD_FILE"
echo "[sc] Hub SSH password: ${SSH_PASSWD}"
if [[ ! -f /logs/ssh_host_rsa ]]; then
  echo "[sc] generating SSH host key..."
  ssh-keygen -t rsa -b 2048 -m PEM -N "" -f /logs/ssh_host_rsa -C "starconflict-hub" >/dev/null 2>&1
  chmod 600 /logs/ssh_host_rsa
fi

echo "[sc] wait mongo $MONGO_HOST:$MONGO_PORT (120s)..."
for i in $(seq 1 120); do
  if nc -z "$MONGO_HOST" "$MONGO_PORT" 2>/dev/null; then echo "[sc] mongo up"; break; fi
  sleep 1
  if [[ "$i" -eq 120 ]]; then echo "[sc][FATAL] mongo недоступен" >&2; exit 1; fi
done
echo "[sc] wait redis $REDIS_HOST:$REDIS_PORT (60s)..."
for i in $(seq 1 60); do
  if nc -z "$REDIS_HOST" "$REDIS_PORT" 2>/dev/null; then echo "[sc] redis up"; break; fi
  sleep 1
  if [[ "$i" -eq 60 ]]; then echo "[sc][FATAL] redis недоступен" >&2; exit 1; fi
done

# ./sc.sh mods: regenerate cloud/data/*.xml from data/gamedata/*.lua with the
# game's own tool, then exit (the tool needs the database config above).
if [[ "${SC_PREPARE:-0}" == "1" ]]; then
  echo "[sc] prepareSharedData: cloud/data/*.xml from data/gamedata ..."
  cd "$CLOUD_DIR"
  wine DedicatedServer.exe -logFileName prepare_shared.log -nullCon -prepareSharedData \
    -ds datasources_defs_build.txt > /logs/prepare_shared.out 2>&1
  rc=$?
  echo "[sc] prepareSharedData exit=$rc"
  exit "$rc"
fi

shutdown() {
  echo "[sc] SIGTERM — останавливаю сервер..."
  wineserver -k || true
  echo "[sc] stopped."
  exit 0
}
trap shutdown TERM INT

echo "[sc] start Hub.exe... (services take 1-3 min; check with ./sc.sh status)"
echo "[sc] players connect with: server ${SERVER_HOST}, port 3801"
cd "$CLOUD_DIR"
wine "$HUB_EXE" 2>&1 | tee "$HUB_LOG" &
HUB_PID=$!
echo "[sc] Hub pid=$HUB_PID, log: $HUB_LOG"
wait "$HUB_PID"

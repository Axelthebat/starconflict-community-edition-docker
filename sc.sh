#!/usr/bin/env bash
# Star Conflict unofficial server — one helper for everything.
# Run `./sc.sh help` for the list of commands.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

APP_ID=212070
SERVER=starconflict-server
MONGO=starconflict-mongo
DB=cosmosim_root
GAME_LOGS=/opt/wineprefix/drive_c/users/root/AppData/Local/Targem/StarConflict/cloud/Hub/logs
LOGIN_PORT=3801

c_ok()   { printf '\033[32m%s\033[0m\n' "$*"; }
c_warn() { printf '\033[33m%s\033[0m\n' "$*" >&2; }
die()    { printf '\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

# Use sudo for docker only when the user is not in the docker group.
DOCKER=(docker)
docker info >/dev/null 2>&1 || DOCKER=(sudo docker)
dc()   { "${DOCKER[@]}" compose "$@"; }
dk()   { "${DOCKER[@]}" "$@"; }

env_get() { # env_get KEY DEFAULT
  local v=""
  [[ -f .env ]] && v="$(grep -E "^$1=" .env | tail -1 | cut -d= -f2- || true)"
  echo "${v:-$2}"
}
env_set() { # env_set KEY VALUE (creates .env from the example if needed)
  [[ -f .env ]] || cp .env.example .env
  if grep -qE "^$1=" .env; then
    sed -i "s|^$1=.*|$1=$2|" .env
  else
    echo "$1=$2" >> .env
  fi
}
game_dir() { readlink -f "$(env_get GAME_DIR ./game)" 2>/dev/null || env_get GAME_DIR ./game; }
mongo_eval() { dk exec "$MONGO" mongo --quiet "$DB" --eval "$1"; }

# ---------------------------------------------------------------- commands

cmd_help() {
  cat <<EOF
Usage: ./sc.sh <command> [args]

First time
  setup                 guided setup: game files, .env, build and start
  download [steamUser]  download/update the game with SteamCMD into GAME_DIR
  check                 check Docker, kernel (vsyscall), game files and .env

Day to day
  up | down | restart   start / stop / restart the server
  status                containers, services ready (17 = ok) and login address
  logs [name]           follow logs: no name = container output;
                        hub, lb, shard, auth, mm, dedi, or any log name part
  console               Hub SSH console (help, uptime, enterMaintenanceMode 5, quit)

Players and data
  money <login> <credits> [gold]   set an account's credits (and GS)
  starter <credits> [gold]         what NEW accounts start with
  grant <credits> [gold]           raise ALL accounts to at least these values
  items-x <factor>                 multiply item/material amounts of ALL accounts
  rank <n>                         minimum account rank (clearance) for everyone, 0 = off
  ships all|default                best 250 player ships for every existing account /
                                   starter pack back to its original ship
  shop cheap [n]|freecraft|caps <x>|restore
                                   shop prices to n (default 1) / free, unlocked crafting /
                                   material stock limits x<x> / original store.xml
  maxout [off]                     every account: materials to their limit, max synergy
                                   on every ship, free synergy and XP pools full; then
                                   keeps materials full for all accounts, new ones too
                                   (off = stop refilling)
  mods [apply|off|status]          rebuild GAME_DIR from GAME_CLEAN, apply scripts/mods.py to
                                   the game lua + server config, regenerate cloud/data with the
                                   game's own tool (status = fingerprint players must match)
  unlock [off]                     everything for every account, new ones too, kept
                                   by the rules service: ships (250), materials, max
                                   synergy, XP pools (off = stop)
  backup                           dump the database into ./backups/
  restore <folder>                 restore a backup (replaces current data)
  reset                            wipe ALL progress (asks first)

Debug
  debug on|off          protocol logs of the battle server (dedi logs)
  build                 rebuild the server image
EOF
}

cmd_check() {
  local bad=0
  command -v docker >/dev/null || die "Docker is not installed: https://docs.docker.com/engine/install/"
  dc version >/dev/null 2>&1 || die "Docker Compose plugin missing (docker compose)."
  c_ok "docker + compose: ok"

  # mongo:2.6 uses an old glibc that needs vsyscall emulation; without it the
  # container dies instantly with exit code 139.
  if grep -q 'vsyscall=emulate' /proc/cmdline 2>/dev/null; then
    c_ok "kernel vsyscall=emulate: ok"
  elif dk run --rm mongo:2.6 mongod --version >/dev/null 2>&1; then
    c_ok "mongo:2.6 runs on this kernel: ok"
  else
    c_warn "mongo:2.6 crashes on this kernel. Add vsyscall=emulate to the kernel command line:"
    c_warn "  Debian/Ubuntu: echo 'GRUB_CMDLINE_LINUX_DEFAULT=\"\$GRUB_CMDLINE_LINUX_DEFAULT vsyscall=emulate\"' | sudo tee /etc/default/grub.d/99-vsyscall.cfg && sudo update-grub && sudo reboot"
    c_warn "  Other distros: add vsyscall=emulate to GRUB_CMDLINE_LINUX_DEFAULT in /etc/default/grub, update grub, reboot."
    bad=1
  fi

  local gd; gd="$(game_dir)"
  if [[ -f "$gd/cloud/Hub.exe" ]]; then c_ok "game files: $gd"
  else c_warn "game files not found in $gd (run ./sc.sh download, or set GAME_DIR in .env)"; bad=1; fi

  if [[ -f .env ]]; then c_ok ".env: SERVER_HOST=$(env_get SERVER_HOST 127.0.0.1)"
  else c_warn ".env missing (run ./sc.sh setup)"; bad=1; fi
  return $bad
}

cmd_download() {
  local user="${1:-}" gd; gd="$(game_dir)"
  [[ -n "$user" ]] || read -rp "Steam login (an account with Star Conflict in its library): " user
  [[ -n "$user" ]] || die "Steam login is required (anonymous download is not allowed for this game)."
  mkdir -p "$gd"
  echo "Downloading app $APP_ID into $gd (~12 GB). SteamCMD asks for password and Steam Guard code."
  local args=(+@sSteamCmdForcePlatformType windows +force_install_dir "$gd" +login "$user" +app_update "$APP_ID" validate +quit)
  if command -v steamcmd >/dev/null; then
    steamcmd "${args[@]}"
  elif [[ -x /usr/games/steamcmd ]]; then
    /usr/games/steamcmd "${args[@]}"
  else
    # No local SteamCMD: run it in a container. The login session is kept in
    # the sc-steamcmd volume so updates do not ask for Steam Guard again.
    args=(+@sSteamCmdForcePlatformType windows +force_install_dir /game +login "$user" +app_update "$APP_ID" validate +quit)
    dk run -it --rm -v "$gd:/game" -v sc-steamcmd:/root steamcmd/steamcmd:latest "${args[@]}"
  fi
  [[ -f "$gd/cloud/Hub.exe" ]] && c_ok "Game ready in $gd" || die "Download did not finish (no cloud/Hub.exe)."
}

cmd_setup() {
  echo "== Star Conflict unofficial server: setup =="
  [[ -f .env ]] || cp .env.example .env

  # 1. game files
  local gd; gd="$(game_dir)"
  if [[ ! -f "$gd/cloud/Hub.exe" ]]; then
    local steam
    for steam in ~/.steam/steam/steamapps/common/"star conflict" ~/.local/share/Steam/steamapps/common/"star conflict" \
                 ~/.steam/steam/steamapps/common/"Star Conflict" ~/.local/share/Steam/steamapps/common/"Star Conflict"; do
      if [[ -f "$steam/cloud/Hub.exe" ]]; then
        read -rp "Found the game in '$steam'. Use it? [Y/n] " a
        [[ "${a,,}" == n* ]] || { env_set GAME_DIR "$steam"; gd="$steam"; }
        break
      fi
    done
  fi
  if [[ ! -f "$gd/cloud/Hub.exe" ]]; then
    read -rp "Game files not found. Download now with SteamCMD into ./game? [Y/n] " a
    [[ "${a,,}" == n* ]] && die "Set GAME_DIR in .env to your 'star conflict' folder and run setup again."
    env_set GAME_DIR ./game
    cmd_download
  fi

  # 2. address players will use
  local lan pub host
  lan="$(hostname -I 2>/dev/null | awk '{print $1}')"
  pub="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
  echo
  echo "Who will play on this server?"
  echo "  1) only this computer             -> 127.0.0.1"
  echo "  2) my home network (LAN)          -> ${lan:-?}"
  echo "  3) the internet (VPS / port fwd)  -> ${pub:-?}"
  echo "  4) type another address (VPN, domain IP)"
  read -rp "Choose [1-4]: " a
  case "$a" in
    2) host="$lan" ;;
    3) host="$pub" ;;
    4) read -rp "Address: " host ;;
    *) host=127.0.0.1 ;;
  esac
  [[ -n "$host" ]] || die "Could not detect the address; run setup again and pick 4."
  env_set SERVER_HOST "$host"

  # 3. check, build, start
  echo
  cmd_check || c_warn "Fix the warnings above, then run ./sc.sh up"
  dc build
  dc up -d
  echo
  c_ok "Started. Services need 1-3 minutes: watch with ./sc.sh status"
  if [[ "$host" == 127.0.0.1 ]]; then
    echo "In the game client pick 'localhost' (or 'server' 127.0.0.1, port $LOGIN_PORT)."
  else
    echo "In the game client pick 'server', address $host, port $LOGIN_PORT."
    echo "Open/forward TCP+UDP: 3800-3830, 3850, 35000-35099, 9000-9010."
  fi
}

cmd_status() {
  dc ps
  if ! dk ps --format '{{.Names}}' | grep -qx "$SERVER"; then c_warn "server container is not running"; return 1; fi
  # Count services registered since the Hub's last start (its banner line).
  local n
  n="$(dk exec "$SERVER" sh -c "f=\$(ls -t $GAME_LOGS/hub_*.log 2>/dev/null | head -1); [ -n \"\$f\" ] && awk '/\\/\\/ Hub /{c=0} /registered itself/{c++} END{print c+0}' \"\$f\" || echo 0")"
  echo
  if (( n >= 17 )); then c_ok "services ready: $n/17"
  else c_warn "services ready: $n/17 (still starting? wait 1-3 min; if it stays low: ./sc.sh logs)"; fi
  echo "players connect with: server $(env_get SERVER_HOST 127.0.0.1), port $LOGIN_PORT"
}

cmd_logs() {
  local what="${1:-}"
  case "$what" in
    "")    dc logs -f --tail 100 sc-server; return ;;
    lb)    what=loadbalancer ;;
    auth)  what=authenticator ;;
    mm)    what=matchmaker ;;
    dedi)  what=dediserver ;;
    mongo|redis) dc logs -f --tail 100 "$what"; return ;;
  esac
  local f
  f="$(dk exec "$SERVER" sh -c "find $GAME_LOGS -name '*$what*.log' -printf '%T@ %p\n' | sort -n | tail -1 | cut -d' ' -f2-")"
  [[ -n "$f" ]] || die "no log matching '$what'. Available: $(dk exec "$SERVER" sh -c "ls $GAME_LOGS" | tr '\n' ' ')"
  echo "== $f"
  dk exec "$SERVER" tail -n 100 -f "$f"
}

cmd_money() {
  local login="${1:-}" credits="${2:-}" gold="${3:-}"
  [[ -n "$login" && "$credits" =~ ^[0-9]+$ ]] || die "usage: ./sc.sh money <login> <credits> [gold]"
  [[ "$login" != *[\'\"\\]* ]] || die "login must not contain quotes or backslashes"
  [[ -z "$gold" || "$gold" =~ ^[0-9]+$ ]] || die "gold must be a number"
  (( credits <= 2147483647 )) || c_warn "values above 2147483647 may show wrong in the client UI"
  local set="credits:NumberLong($credits)"
  [[ -n "$gold" ]] && set="$set,goldCredits:NumberLong($gold)"
  local r
  r="$(mongo_eval "var r=db.accounts.update({username:'$login'},{\$set:{$set}}); print(r.nMatched)")"
  [[ "$r" == 1 ]] || die "account '$login' not found (it is created on first login)"
  c_ok "updated '$login'. If the player was online: ./sc.sh restart, then log in again."
}

cmd_starter() {
  local credits="${1:-}" gold="${2:-0}" f
  [[ "$credits" =~ ^[0-9]+$ && "$gold" =~ ^[0-9]+$ ]] || die "usage: ./sc.sh starter <credits> [gold]"
  f="$(game_dir)/cloud/data/starter_pack.xml"
  [[ -f "$f" ]] || die "$f not found"
  [[ -f "$f.orig" ]] || cp "$f" "$f.orig"
  sed -i -E "s/(<StarterPack[^>]*\bcredits=\")[0-9]+/\1$credits/; s/(<StarterPack[^>]*\bgoldCredits=\")[0-9]+/\1$gold/" "$f"
  grep '<StarterPack' "$f"
  c_ok "new accounts get these values after ./sc.sh restart (original kept in starter_pack.xml.orig)."
}

# Changes to all accounts need the server stopped: the Shard keeps online
# accounts in memory and would write the old values back on logout.
offline_edit() { # offline_edit "<mongo js>"
  cmd_backup
  dc stop sc-server
  mongo_eval "$1"
  dc start sc-server
  echo "Server restarting. Check with ./sc.sh status"
}

cmd_grant() {
  local credits="${1:-}" gold="${2:-0}"
  [[ "$credits" =~ ^[0-9]+$ && "$gold" =~ ^[0-9]+$ ]] || die "usage: ./sc.sh grant <credits> [gold]"
  offline_edit "var n=0; db.accounts.find().forEach(function(a){ var s={};
    if (Number(a.credits) < $credits) s.credits=NumberLong($credits);
    if (Number(a.goldCredits) < $gold) s.goldCredits=NumberLong($gold);
    if (Object.keys(s).length) { db.accounts.update({_id:a._id},{\$set:s}); n++; } });
    print('accounts raised: '+n);"
}

cmd_items_x() {
  local f="${1:-}"
  [[ "$f" =~ ^[0-9]+$ && "$f" -ge 1 ]] || die "usage: ./sc.sh items-x <whole factor, e.g. 2>"
  # Amounts are int32 in the database: keep that type (NumberInt).
  offline_edit "var n=0; db.accounts.find().forEach(function(a){ var s={};
    if (a.items) { a.items.forEach(function(i){ i.amount=NumberInt(Math.min(Number(i.amount)*$f, 2147483647)); }); s.items=a.items; }
    if (a.craftResources) { for (var k in a.craftResources) a.craftResources[k]=NumberInt(Math.min(Number(a.craftResources[k])*$f, 2147483647)); s.craftResources=a.craftResources; }
    db.accounts.update({_id:a._id},{\$set:s}); n++; });
    print('accounts updated: '+n);"
}

cmd_rank() {
  local n="${1:-}"
  [[ "$n" =~ ^[0-9]+$ ]] || die "usage: ./sc.sh rank <minimum account rank, 0 = off>"
  env_set MIN_ACCOUNT_RANK "$n"
  dc up -d rules
  c_ok "minimum account rank = $n (applied every $(env_get RULES_INTERVAL 30)s; players see it after relogging)"
}

cmd_ships() {
  local mode="${1:-}" list
  [[ "$mode" == all || "$mode" == default ]] || die "usage: ./sc.sh ships all|default"
  dk ps --format '{{.Names}}' | grep -qx "$SERVER" || die "start the server first (./sc.sh up)"
  if [[ "$mode" == all ]]; then
    # Not through the starter pack: a big pack crashes account creation
    # (Achievements.cpp "value != 0"), so ships go straight into the DB.
    # The starter pack only applies when an account is created, so
    # existing accounts get the ships written into the database.
    list="$(dk exec -i "$SERVER" python3 - list < scripts/starter-ships.py)"
    offline_edit "var ships=$list; $(cat scripts/give-ships.js)"
    c_ok "every existing account has the ships (run it again for accounts created later)."
  else
    dk exec -i "$SERVER" python3 - default < scripts/starter-ships.py
    dc restart sc-server
    c_ok "starter pack back to the original ship(s) (ships already given stay)."
  fi
}

store_tool() { dk exec -i "$SERVER" python3 - "$@" < scripts/store-tool.py; }

cmd_shop() {
  local mode="${1:-}"
  case "$mode" in
    cheap)     store_tool cheap "${2:-1}" ;;
    freecraft) store_tool freecraft ;;
    caps)      store_tool caps "${2:-100}" ;;
    restore)   store_tool restore ;;
    *) die "usage: ./sc.sh shop cheap [price]|freecraft|caps <factor>|restore" ;;
  esac
  dc restart sc-server
  c_ok "shop data changed; server restarting (./sc.sh status)."
}

cmd_maxout() {
  local res syn
  if [[ "${1:-}" == off ]]; then
    rm -f rules.d/maxout.js
    dc up -d --force-recreate rules
    c_ok "materials are no longer refilled automatically."
    return
  fi
  res="$(store_tool resources)"
  syn="$(store_tool synergy)"
  cmd_backup
  dc stop sc-server
  mongo_eval "var res=$res; $(cat scripts/max-resources.js)"
  mongo_eval "var syn=$syn; var pool=1000000000; $(cat scripts/max-progress.js)"
  # From now on the rules service keeps every account's materials full,
  # accounts created later included (./sc.sh maxout off stops it).
  mkdir -p rules.d
  echo "var autoRes=$res;" > rules.d/maxout.js
  dc up -d --force-recreate rules
  dc start sc-server
  echo "Server restarting. Check with ./sc.sh status"
}

cmd_unlock() {
  if [[ "${1:-}" == off ]]; then
    rm -f rules.d/unlock.js
    dc up -d --force-recreate rules
    c_ok "automatic unlocks off (what accounts already have stays)."
    return
  fi
  dk ps --format '{{.Names}}' | grep -qx "$SERVER" || die "start the server first (./sc.sh up)"
  local ships syn
  ships="$(dk exec -i "$SERVER" python3 - list < scripts/starter-ships.py)"
  syn="$(store_tool synergy)"
  mkdir -p rules.d
  # Materials are not given here (./sc.sh maxout does that once).
  { echo "var autoShips=$ships;"; echo "var autoSyn=$syn;"
    echo "var autoPool=1000000000;"; echo "var autoCredits=2000000000;"
    echo "var autoGold=500000000;"; } > rules.d/unlock.js
  # Max account rank (25) directly: ranking up through the XP pool takes
  # ~30 s per rank and makes the login slow.
  env_set MIN_ACCOUNT_RANK 25
  dc up -d --force-recreate rules
  c_ok "every account, new ones too: ships (up to 250), max synergy, XP pools, credits and GS,"
  c_ok "applied by the rules service every $(env_get RULES_INTERVAL 30)s; players see it after relogging."
}

# ---------------------------------------------------------------- mods
# One source of truth: the game's lua (data/gamedata). GAME_CLEAN is an
# untouched copy of the game; GAME_DIR is rebuilt from it, scripts/mods.py
# changes the lua (+ server-only config), and the game's own tool regenerates
# cloud/data/*.xml from that lua. Players run the same mods.py on their game.

rebuild_game() { # rebuild_game <clean> <dest>
  local clean="$1" gd="$2"
  [[ -f "$clean/cloud/Hub.exe" ]] || die "GAME_CLEAN ($clean) is not a game folder: ./sc.sh download into it"
  [[ "$(cd "$clean" && pwd -P)" != "$(mkdir -p "$gd" && cd "$gd" && pwd -P)" ]] || die "GAME_DIR must not be GAME_CLEAN"
  if [[ -n "$(ls -A "$gd" 2>/dev/null)" && ! -f "$gd/.sc-built" ]]; then
    die "GAME_DIR ($gd) was not made by ./sc.sh mods; point GAME_DIR to a new empty folder"
  fi
  rm -rf "$gd.new"
  # hard links for the big read-only content; real copies where files change
  cp -al "$clean" "$gd.new" 2>/dev/null || cp -a "$clean" "$gd.new"
  local d
  for d in cloud data/gamedata sys_data; do
    rm -rf "${gd:?}.new/$d"; cp -a "$clean/$d" "$gd.new/$d"
  done
  touch "$gd.new/.sc-built"
  rm -rf "${gd:?}.old"; mv "$gd" "$gd.old"; mv "$gd.new" "$gd"; rm -rf "${gd:?}.old"
}

cmd_mods() {
  local mode="${1:-apply}" clean gd
  clean="$(env_get GAME_CLEAN "")"; gd="$(game_dir)"
  case "$mode" in
    status)
      dc run --rm --no-deps -T --entrypoint python3 sc-server - fingerprint /opt/sc < scripts/mods.py
      return ;;
    apply|off) ;;
    *) die "usage: ./sc.sh mods [apply|off|status]" ;;
  esac
  [[ -n "$clean" ]] || die "set GAME_CLEAN in .env (an untouched copy of the game, e.g. ./game-clean)"
  cmd_backup
  dc stop sc-server
  trap 'dc up -d sc-server' EXIT
  rebuild_game "$clean" "$gd"
  if [[ "$mode" == apply ]]; then
    dc run --rm --no-deps -T --entrypoint python3 sc-server - server /opt/sc ${MODS_CLIENT:+--client-mods} < scripts/mods.py
    dc up -d mongo redis
    dc run --rm -e SC_PREPARE=1 sc-server || die "prepareSharedData failed (see the sc-logs volume: prepare_shared.out)"
  fi
  trap - EXIT
  dc up -d sc-server rules
  c_ok "game rebuilt from GAME_CLEAN ($mode). Players: python3 mods.py client (see README)."
}

cmd_backup() {
  local dir="backups/$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$dir"
  dk exec "$MONGO" sh -c 'rm -rf /tmp/dump && mongodump --quiet --out /tmp/dump'
  dk cp "$MONGO:/tmp/dump/." "$dir/"
  c_ok "backup saved in $dir"
}

cmd_restore() {
  local dir="${1:-}"
  [[ -d "$dir" ]] || die "usage: ./sc.sh restore backups/<date>"
  read -rp "This REPLACES the current database with $dir. Continue? [y/N] " a
  [[ "${a,,}" == y* ]] || exit 0
  dc stop sc-server
  dk exec "$MONGO" rm -rf /tmp/restore
  dk cp "$dir/." "$MONGO:/tmp/restore/"
  dk exec "$MONGO" mongorestore --quiet --drop /tmp/restore
  dc start sc-server
  c_ok "restored from $dir"
}

cmd_reset() {
  read -rp "Delete ALL accounts and progress (database volumes)? Type 'reset' to confirm: " a
  [[ "$a" == reset ]] || exit 0
  dc down -v
  c_ok "wiped. Start again with ./sc.sh up"
}

cmd_debug() {
  local f; f="$(game_dir)/cloud/data/dediserver_local.cfg"
  case "${1:-}" in
    on)
      printf '%s\n' "// written by ./sc.sh debug on" "set net_packetLogger 1" "set net_dumpSnapshots 1" \
        "set net_dumpCloudMsg 1" "set net_dumpConnections 1" > "$f"
      c_ok "battle protocol logs ON for the next battles (./sc.sh logs dedi)";;
    off)
      rm -f "$f"; c_ok "battle protocol logs OFF";;
    *) die "usage: ./sc.sh debug on|off";;
  esac
}

case "${1:-help}" in
  help|-h|--help) cmd_help ;;
  check)    cmd_check ;;
  download) shift; cmd_download "$@" ;;
  setup)    cmd_setup ;;
  up)       dc up -d; echo "Starting. Check with ./sc.sh status" ;;
  down)     dc down ;;
  restart)  dc up -d; dc restart sc-server; echo "Restarting. Check with ./sc.sh status" ;;
  build)    dc build ;;
  status)   cmd_status ;;
  logs)     shift; cmd_logs "$@" ;;
  console)  shift; exec scripts/hub-console.sh "$@" ;;
  money)    shift; cmd_money "$@" ;;
  starter)  shift; cmd_starter "$@" ;;
  grant)    shift; cmd_grant "$@" ;;
  items-x)  shift; cmd_items_x "$@" ;;
  rank)     shift; cmd_rank "$@" ;;
  ships)    shift; cmd_ships "$@" ;;
  shop)     shift; cmd_shop "$@" ;;
  maxout)   shift; cmd_maxout "$@" ;;
  unlock)   shift; cmd_unlock "$@" ;;
  mods)     shift; cmd_mods "$@" ;;
  backup)   cmd_backup ;;
  restore)  shift; cmd_restore "$@" ;;
  reset)    cmd_reset ;;
  debug)    shift; cmd_debug "$@" ;;
  *) cmd_help; exit 1 ;;
esac

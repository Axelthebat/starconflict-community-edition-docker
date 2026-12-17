# Star Conflict — Unofficial Server in Docker

**English** · [Português](README.pt-BR.md)

A self-hosted Star Conflict server: the game's own server programs run
under Wine in a container, next to MongoDB and Redis. One script,
`./sc.sh`, downloads the game, configures, starts, and maintains it.

> [!IMPORTANT]
> Not affiliated with Gaijin. On October 9, 2026 Gaijin shut down Star
> Conflict's official servers. Their notice, briefly:
>
> - you may use the server files, modify the game, and connect to
>   unofficial servers;
> - **monetization is forbidden**; a public server must be labelled
>   **"Unofficial Server"**;
> - never type your Gaijin account credentials on an unofficial server —
>   use any made-up login (accounts are created automatically).
>
> Full text at [star-conflict.com](https://star-conflict.com/ru/).
> This repo contains **no game files**: everyone downloads them from Steam.

## Contents

- [Quick start](#quick-start)
- [Requirements](#requirements)
- [Getting the game files](#getting-the-game-files)
- [Connecting players](#connecting-players)
- [Hosting: home, LAN, VPS and cloud](#hosting-home-lan-vps-and-cloud)
- [Configuration (`.env`)](#configuration-env)
- [`sc.sh` commands](#scsh-commands)
- [Making changes](#making-changes)
- [Debugging](#debugging)
- [Troubleshooting](#troubleshooting)
- [How it works](#how-it-works)

## Quick start

```bash
git clone https://github.com/Axelthebat/starconflict-community-edition-docker starconflict
cd starconflict
./sc.sh setup
```

`setup` asks a few questions and does everything else: finds or downloads
the game, writes `.env`, builds the image and starts the server. Then:

```bash
./sc.sh status    # wait until "services ready: 17/17" (1-3 minutes)
```

In the game client: choose **server**, type the address `setup` showed,
port **3801**, and any login/password (the account is created on first
login).

## Requirements

- Linux x86_64 (recommended; macOS ARM works with emulation, slower).
- Docker 24+ with the compose plugin.
- 4+ GB RAM, ~20 GB disk (12 GB game + images + databases).
- A Steam account with Star Conflict in its library (free).
- **Kernel with `vsyscall=emulate`** — MongoDB 2.6 (the only version the
  game's driver works with) crashes instantly without it on modern
  kernels. `./sc.sh check` tests it and prints the fix. In short, on
  Debian/Ubuntu:

  ```bash
  echo 'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT vsyscall=emulate"' \
    | sudo tee /etc/default/grub.d/99-vsyscall.cfg
  sudo update-grub && sudo reboot
  ```

  Other distros: add `vsyscall=emulate` to `GRUB_CMDLINE_LINUX_DEFAULT` in
  `/etc/default/grub`, regenerate the grub config, reboot.

## Getting the game files

The server needs the `cloud/`, `data/` and `sys_data/` folders of the
**same game build** your players use. Three ways:

1. **`./sc.sh download`** (recommended, no desktop needed). Uses SteamCMD
   (installed, or automatically in a container) and downloads ~12 GB into
   `./game`. It asks for your Steam password and Steam Guard code once;
   later runs reuse the session. Run it again to update the game.
2. **Existing Steam install:** set `GAME_DIR` in `.env` to the
   `star conflict` folder (e.g. `~/.steam/steam/steamapps/common/star conflict`).
   `setup` finds it automatically. No copy, no extra disk.
3. **Copy:** `./scripts/sync-game.sh "<star conflict folder>"` copies only
   what the server needs into `./game`.

Manual SteamCMD command, if you need it (also how players can download
the Windows client on Linux):

```bash
steamcmd +@sSteamCmdForcePlatformType windows +force_install_dir ~/starconflict \
  +login <steam_login> +app_update 212070 validate +quit
```

> Steam Guard tip: if SteamCMD keeps saying `Two-factor code mismatch`,
> type everything in one line at the `Steam>` prompt right after a fresh
> code appears: `login <user> <password> <code>`.

## Connecting players

Login screen of the game client:

| Where the player is | Choose | Address | Port |
|---|---|---|---|
| Same PC as the server | **localhost** (or **server** `127.0.0.1`) | — | 3801 |
| Same home network | **server** | server's LAN IP | **3801** |
| Internet | **server** | server's public/VPN IP | **3801** |

- Port **3801** is the LoadBalancer, where clients log in. Port 3850 is
  the Hub (internal); a client pointed at 3850 connects but gets
  "general error" after a few seconds.
- The client must be the same build as the server's game files.
- Linux players: the Windows client works with Proton/Wine (Heroic,
  Lutris, Steam "non-Steam game"), launching `win64/game.exe`.

## Hosting: home, LAN, VPS and cloud

`SERVER_HOST` in `.env` is the address the server hands to clients for the
hangar and for battles, so it must be the address **players** reach:

| Scenario | `SERVER_HOST` | Network |
|---|---|---|
| Play on the same PC | `127.0.0.1` | nothing to open |
| LAN party | LAN IP of the server | allow the ports in the server's firewall |
| Internet from home | public IP | forward the ports on the router |
| VPS / cloud VM | the VM's public IP | open the ports in the provider firewall |
| VPN (Tailscale, ZeroTier…) | the server's VPN IP | nothing to open |

Ports to open/forward, **TCP and UDP**:

| Ports | Service |
|---|---|
| `3801` (inside `3800–3830`) | LoadBalancer — client login |
| `3800–3830` | other services (Shard `3802`, Chat `3815`, …) |
| `3850` | Hub |
| `35000–35099` | battles (one port per running battle) |
| `9000–9010` | spare service ports |

Never expose `27017` (MongoDB), `6379` (Redis) or `2222` (Hub console):
they are bound to `127.0.0.1` on purpose.

### Cloud notes (verified on Google Cloud)

- Use a regular VM, **not spot/preemptible**: those are deleted on
  preemption, game files and database included.
- Reserve a **static IP**, otherwise `SERVER_HOST` breaks on reboot.
- e2-standard-4 (4 vCPU, 16 GB) is comfortable; 2 vCPU / 8 GB works for a
  few players.
- The VPC MTU is 1460: keep `DOCKER_MTU=1460` (the default). With 1500,
  large replies are silently dropped.
- Debian 12 images need the `vsyscall=emulate` step above.
- Firewall rule example (GCP):

  ```bash
  gcloud compute firewall-rules create sc-server-game --network=default \
    --direction=INGRESS --target-tags=sc-server --source-ranges=0.0.0.0/0 \
    --allow=tcp:3800-3830,udp:3800-3830,tcp:3850,udp:3850,tcp:35000-35099,udp:35000-35099,tcp:9000-9010,udp:9000-9010
  ```

### Behind a reverse proxy / DNAT

If the public IP is on another machine (VPS in front of a home server),
DNAT the ports above (TCP+UDP) to the game host **plus SNAT/MASQUERADE**
for the return path, and set `SERVER_HOST` to the public IP. Without SNAT,
battle replies leave from the wrong IP and the client drops them.

## Configuration (`.env`)

`./sc.sh setup` creates it; edit by hand and apply with `./sc.sh restart`.

| Variable | Default | Meaning |
|---|---|---|
| `SERVER_HOST` | `127.0.0.1` | Address players reach (see [Hosting](#hosting-home-lan-vps-and-cloud)) |
| `SERVER_PORT` | `3850` | Hub port (players do not type it) |
| `GAME_DIR` | `./game` | Folder with the game files |
| `DOCKER_MTU` | `1460` | Container network MTU; must not exceed the host's |
| `SSH_PASSWD` | empty = random | Hub console password; short, letters/digits only |
| `PATCH_SECURITY` | `0` | Old-build battle guard; build 1.99.0.167303 does not need it |
| `MIN_ACCOUNT_RANK` | `0` | Minimum account rank for all accounts (`0` = off) |
| `RULES_INTERVAL` | `30` | Seconds between account-rule runs |

## `sc.sh` commands

| Command | What it does |
|---|---|
| `setup` | Guided first setup (game files, `.env`, build, start) |
| `download [login]` | Download/update the game with SteamCMD |
| `check` | Checks Docker, kernel, game files, `.env` |
| `up` / `down` / `restart` | Start / stop / restart |
| `status` | Containers, services ready (17 = ok), login address |
| `logs [name]` | Follow logs: container, or `hub`, `lb`, `shard`, `auth`, `mm`, `dedi`, any name part |
| `console` | Hub SSH console (`help`, `uptime`, `enterMaintenanceMode 5`, `quit`) |
| `money <login> <credits> [gold]` | Set one account's credits/GS |
| `starter <credits> [gold]` | What **new** accounts start with |
| `grant <credits> [gold]` | Raise **all** accounts to at least these values |
| `items-x <factor>` | Multiply item and material amounts of all accounts |
| `rank <n>` | Minimum account rank ("clearance") for everyone, new accounts included; `0` = off |
| `ships all\|default` | The best 250 player ships (crafted and premium first) for every existing account; run it again for accounts created later / starter pack back to its original ship |
| `shop cheap [n]` | Every shop price (credits and GS, evolution upgrades included) to `n`, default 1; ships only if premium or craftable |
| `shop freecraft` | Every crafting recipe known by everyone, no ship/research requirement, costs 0 |
| `shop caps <x>` | Material stock limits × `x` (default 100) |
| `shop restore` | Original `store.xml` (prices, recipes, limits) |
| `maxout` | Every account: all materials (and recipe parts such as `ship_part_craft_*`, cabins) up to their limit, max synergy on every ship, free synergy and free XP pools full. From then on the `rules` service keeps materials full for every account, new ones included |
| `maxout off` | Stop refilling materials automatically |
| `unlock` / `unlock off` | Everything for every account, new ones included, kept by the `rules` service: ships (250, best first), materials, max synergy, XP pools. Writes `rules.d/unlock.js`; updates are guarded by the account `ver` field, so it is safe while the server runs. Players see it after relogging |
| `backup` / `restore <dir>` | Database dump into `./backups/` / restore |
| `reset` | Wipe all accounts and progress (asks first) |
| `debug on\|off` | Battle-server protocol logs |
| `build` | Rebuild the image |

Commands that change all accounts (`grant`, `items-x`) back up the
database first and restart the server, because online accounts live in
memory and would be written back with old values.

## Making changes

Game files are mounted into the container (not copied into the image), so
edits only need `./sc.sh restart`, never a rebuild.

### Economy and accounts

- One player: `./sc.sh money <login> 2000000000 500000000`.
- Everyone: `./sc.sh grant …`, `./sc.sh items-x 2`.
- New players: `./sc.sh starter 2000000000 500000000` edits
  `cloud/data/starter_pack.xml` (original kept as `.orig`). The file also
  lists the starting ships (`<Vessel defName=…>`).
- All ships: `./sc.sh ships all` writes every player ship of the game build
  (~330: every `Ship_Race…` ship plus the first ship of each evolution
  line — premium ST, Ellydium, Salyut, Helicon, UFO) into the starter
  pack for new accounts, and adds the missing ones straight into every
  existing account (`scripts/give-ships.js`, server stopped, backup first).
  `./sc.sh ships default` restores the original pack; ships already given
  stay.
- Account rank ("clearance"): `./sc.sh rank 10`. The starter pack cannot
  set it, so the `rules` service (`scripts/rules.js`) raises every account
  below the minimum every `RULES_INTERVAL` seconds; a new player sees it
  after logging in again. Add more periodic rules to `scripts/rules.js`.
- Keep values ≤ 2 147 483 647: the client UI may show bigger numbers wrong.
- Anything else in an account: MongoDB at `127.0.0.1:27017`, database
  `cosmosim_root`, collection `accounts` (any MongoDB GUI, or
  `docker exec -it starconflict-mongo mongo cosmosim_root`). Useful fields:
  `credits`, `goldCredits`, `tokenCredits`, `items[].amount`,
  `craftResources`, `vessels`, `accountRank`, `raceRep`, `premiumTill`.
  Stop the server first (`docker compose stop sc-server`) or your change
  may be overwritten.

### Changing the starting setup (cheat sheet)

| What | Change it with | Who gets it | Undo |
|------|----------------|-------------|------|
| Starting credits / GS | `./sc.sh starter <credits> <gs>` then `./sc.sh restart` | new accounts | `./sc.sh starter 0 0` |
| Credits / GS for everyone now | `./sc.sh grant <credits> <gs>` (only raises, never lowers) | existing accounts | restore a backup |
| One player's balance | `./sc.sh money <login> <credits> <gs>` | that account | run it again |
| Ships | `./sc.sh ships all` (existing accounts) | accounts that exist when you run it | restore a backup |
| Clearance (account rank) | `./sc.sh rank <n>` | everyone, every `RULES_INTERVAL` s | `./sc.sh rank 0` (stops raising; does not lower) |
| Inventory and craft materials | `./sc.sh items-x <factor>` | existing accounts, once | restore a backup |
| Shop prices | `./sc.sh shop cheap 1` | everyone | `./sc.sh shop restore` |
| Crafting: free, all recipes, no requirements | `./sc.sh shop freecraft` | everyone | `./sc.sh shop restore` |
| Material limits | `./sc.sh shop caps 100` | everyone | `./sc.sh shop restore` |
| Materials full, max synergy, XP pools | `./sc.sh maxout` (after `shop caps`) | existing accounts, once | restore a backup |
| Materials always full (new accounts too) | `./sc.sh maxout` (writes `rules.d/maxout.js`) | everyone, every `RULES_INTERVAL` s; players see it after relogging | `./sc.sh maxout off` |

Always `./sc.sh backup` first: changes to existing accounts cannot be
undone in any other way.

**Choosing your own starting ships.** Edit
`<game>/cloud/data/starter_pack.xml` by hand, one line per ship, then
`./sc.sh restart`:

```xml
<?xml version="1.0"?>
<StarterPack credits="2000000000" goldCredits="500000000" tokenCredits="0">
  <Vessel defName="Ship_Race1_M_T1" put_in_battle_slot="1" />
  <Vessel defName="Ship_Race1_L_T5_CraftUniq" />
  <Vessel defName="Ship_ST_Rank5" />
</StarterPack>
```

- Ship names: `grep -o 'Vessel defName="Ship_[^"]*"' <game>/cloud/data/store.xml`.
  Craftable ships have `craftable="1"`, paid ones `isPremium="1"`. Skip
  names with `_part` (parts) and `_Preset` (loadouts). Lines named
  `_Rank<N>` evolve in game: give the lowest rank.
- `put_in_battle_slot="1"` puts the ship in a battle slot; keep the
  original starter ship with it.
- The pack only applies when an account is **created** (resetting
  `starterPackGiven` does not re-send it). To give hand-picked ships to
  existing accounts, stop the server and run `scripts/give-ships.js` with
  your list (`only` limits it to one login):

  ```bash
  ./sc.sh backup && docker compose stop sc-server
  docker exec starconflict-mongo mongo --quiet cosmosim_root --eval \
    "var ships=[\"Ship_Race1_L_T5_CraftUniq\",\"Ship_ST_Rank5\"]; var only=\"<login>\"; $(cat scripts/give-ships.js)"
  docker compose start sc-server
  ```

**Starter pack size.** A starter pack with hundreds of ships crashed
account creation (`Achievements.cpp … value != 0` in the shard log, the
account left half-made), and only the **base** ship of an evolution line
can be given (`only base upgradeable vessel can be given`; bases have
`evolutionMax`). Keep the pack small and give ships with `./sc.sh ships
all` after the account exists.

**Ship limit.** The Shard crashes on login (`FixedArray … m_size <
TMaxSize` in the shard log) when an account has too many ships: 327
crashed, 250 works. `ships all` stops at 250, best ships first.

**Prices, recipes and limits** (`scripts/store-tool.py`, edits
`cloud/data/store.xml`, original kept as `store.xml.orig`):

- `<Item … price= basePrice= premiumPrice= basePremiumPrice=>`: shop price
  in credits / GS. `<NodePrice credits= exp=>`: evolution-ship upgrades.
- `<Blueprint isDefault= requiredShip= requiredNode=>` with
  `<Ingr def= currency= count=>` lines: a crafting recipe and its cost
  (`currency="1"` = credits). `recraftCredits` on `<Vessel>`: ship recraft.
- `<Resource … playerStockLimit=>`: how much of a material a player can hold.
- Ship synergy: `VesselMaxLevel` / `VesselExpPerLevel` in
  `data/gamedata/shared/vessel_grades_progression.lua` (max level by ship
  rank); `maxout` uses it.

The server charges the new values; the client still **shows** its own
(old) prices and costs, because it reads its own copy of the data.

**Server and client use the same rules (`./sc.sh mods`).** The game's rules
live in `data/gamedata/*.lua`; the server's `cloud/data/*.xml` are generated
from them by the game's own tool (`DedicatedServer.exe -prepareSharedData`),
and the client reads the same lua. `scripts/mods.py` changes the lua (plus
server-only config), so server and client can no longer disagree:

By default only what players never read changes (the game lua stays
identical to the players' copy, nothing to install):
- all spec ops (PvE) permanent; XP and credits x3; more loot; events and
  battle pass active until 2030; battle slots free, no rank requirement

With `--client-mods` (then every player must run `mods.py client`):
- crafting: every recipe known, no ship/research requirement, every
  ingredient costs 1 (the game's data check rejects 0); ship parts 1 each
- material limits 2,000,000,000; credits cap 2,000,000,000; tokens 1,000,000
- sector conquest every hour, 55 minutes

Server: set `GAME_CLEAN` in `.env` to an untouched copy of the game
(`GAME_DIR=./game-clean ./sc.sh download` once), then `./sc.sh mods`
rebuilds `GAME_DIR` from it, applies the mods and regenerates the server
data (`./sc.sh mods off` = plain game, `./sc.sh mods status` = fingerprint).

Players run the same mods on their game (Python 3), with the game closed:

```bash
curl -fsSLo mods.py https://raw.githubusercontent.com/Axelthebat/starconflict-community-edition-docker/master/scripts/mods.py
python3 mods.py client "<game folder>"           # or no folder: searches your home
python3 mods.py client "<game folder>" restore   # undo
```

It prints a fingerprint that must be the same as `./sc.sh mods status`.
Then restart the game. Steam "verify files" or a game update undoes it.

### Matchmaker and bots

Everything is in `cloud/data/default_platform_config.lua` (details in the
game's `docs/matchmaking.md`). The server is almost always in low-online
mode (`queuesConfigLo`, `mm_lowOnlineLo = 250`): edit the **Lo** queues.

- 1 player vs 7 bots: `special = { one_against_all = 1, botsCount = 7 }`.
- Bots per queue: `botsCount` in the queue's `special` (0..31, overrides
  the global `cvars.mm_botsCount = 6`).
- Solo start in any mode: `minPlayers = 1` + `botsCount = N`.

### Game data (ships, shop, quests)

Data lives in `.lua` files that the client and the battle server read
directly; the other services read `.xml` generated from them. After
changing lua **data** (not configs), regenerate with Mongo running:

```bash
./scripts/prepare-shared.sh
```

### Per-service settings

`cloud/data/*.cfg` (one per service, plus `common.cfg` for all). Put your
overrides in the matching `*_local.cfg` so game updates do not overwrite
them. `cloud.xml`, `common_local.cfg` and `hub_local.cfg` are rewritten on
every start from `.env` — do not edit those.

### Updating the game

```bash
./sc.sh download && ./sc.sh restart
```

Players must update their client to the same build.

## Debugging

### Is it up?

`./sc.sh status` → `services ready: 17/17`. Fewer after 3 minutes: read
`./sc.sh logs` and `./sc.sh logs hub`.

### Logs

All service logs are inside the container in
`/opt/wineprefix/drive_c/users/root/AppData/Local/Targem/StarConflict/cloud/Hub/logs/`:

| Log | `./sc.sh logs …` | Look here for |
|---|---|---|
| `hub_<date>.log` | `hub` | services registering, client connections |
| `*_loadbalancer_*.log` | `lb` | login entry |
| `*_authenticator_*.log` | `auth` | login/password |
| `*_shard_*.log` | `shard` | accounts, purchases, database |
| `*_matchmaker_*.log` | `mm` | queues, battle creation |
| `<date>/dediserver<N>.log` | `dedi` | a battle: map, mode, players, port |

Client logs: `%LOCALAPPDATA%\Targem\StarConflict\logs\<date>\` on Windows,
the same path inside the Wine/Proton prefix on Linux
(`drive_c/users/steamuser/AppData/Local/…` for Proton). `game.net.log`
shows every connection and request.

### Battle protocol logs

```bash
./sc.sh debug on     # next battles log RakNet packets, snapshots, cloud messages
./sc.sh logs dedi
./sc.sh debug off
```

### Network captures

On the server host (battle traffic is encrypted by the engine, but timing
and sizes are visible):

```bash
sudo tcpdump -Z root -i any -n -w login.pcap 'port 3801 or port 3850'
sudo tcpdump -Z root -i any -n -w battle.pcap 'udp portrange 35000-35099'
```

(`-Z root` lets tcpdump write into your home folder.)

### Database

```bash
docker exec -it starconflict-mongo mongo cosmosim_root
> db.accounts.find({}, {username:1, credits:1, goldCredits:1})
```

## Troubleshooting

| Symptom | Cause → fix |
|---|---|
| `starconflict-mongo` restarting, exit code **139** | Kernel without vsyscall emulation → [Requirements](#requirements) |
| Client: "general error" a few seconds after connecting | Wrong port: use **3801**, not 3850 |
| Client connects, then times out on login over the internet | MTU too high → `DOCKER_MTU=1460`, `docker compose down && ./sc.sh up` |
| Server container restarting, last log line is a `patch …` | Old repo version; this one warns and continues. Update the repo |
| `services ready` stuck below 17 | `./sc.sh logs hub`; Mongo up? (`docker ps`) |
| `there is no my node in xml`, Hub restarts | node-check patch did not match this build → open an issue with the Hub version line |
| Battle entry: "network error" | Ports `35000–35099` (TCP+UDP) not open/forwarded |
| Battle server crashes at start, `.dmp` in `Hub/dediserver_exceptions/` | Try `PATCH_SECURITY=1` (older builds) |
| `FailedToParse: 'cursor' option is required` / `InvalidNamespace: system.indexes` | MongoDB newer than 2.6 — only `mongo:2.6` works |
| `int 3` / `0x80000003` when a service starts | addr-assert patch missing → check `patch addr-assert` in `./sc.sh logs` |
| Money/items change does not show | The player was online → use `./sc.sh grant/items-x` or restart, then log in again |
| SteamCMD `No subscription` | Add Star Conflict to that Steam account's library first |

## How it works

- The server `.exe`s are 32-bit Windows programs. Wine runs them in the
  container; the Hub starts the other 16 services listed in
  `cloud/data/cloud.xml` and, per battle, a `DedicatedServer.exe`
  (`-cloudAddr … -hub <host>:3850 -gsid <session> -regionId 1`), which
  listens on UDP `35000+` (RakNet, encrypted).
- MongoDB and Redis run natively next to it. The bundled `mongod.exe` 2.6
  crashes under Wine (`FileAllocator`, `file_allocator.cpp:92`), and the
  game's 2015 driver needs exactly 2.6: it sends `aggregate` without
  `cursor` (3.6+ → `FailedToParse`) and creates indexes through
  `system.indexes` (4.2+ → `InvalidNamespace`).
- The entrypoint applies small runtime patches to the `.exe`s (idempotent,
  strict single-match patterns; a non-matching patch now only warns):
  - `patch-addr-assert.py`: the engine reserves a `VirtualAlloc` pool at an
    unaligned address and demands exactly that address back, else `int3`.
    Wine rounds to 64K, so every `.exe` would crash; the patch turns that
    `int3` into `nop`.
  - `patch-ssh-check.py`: skips a spurious `RSA_check_key` self-test
    failure in `Hub.exe` under Wine so the SSH console on 2222 listens.
  - `patch-node-check.py`: skips Hub's `gethostbyname(gethostname())`
    "my node" match, which never sees `SERVER_HOST` under Wine.
  - `patch-security-check.py` (only with `PATCH_SECURITY=1`): guard for a
    null call in the battle server's crypto init that older builds hit
    when the node address was not local.
- It also rewrites `cloud.xml` (node address = `SERVER_HOST:SERVER_PORT`),
  `common_local.cfg` (database hosts) and `hub_local.cfg` (SSH console) on
  every start, waits for MongoDB/Redis and starts the Hub.

### Hub console

`./sc.sh console` (SSH to `127.0.0.1:2222`, password in `SSH_PASSWD` or
shown in `./sc.sh logs`). The Hub's SSH is 2015-era; the script enables
the legacy algorithms and retries the frequent `key bits do not match`
handshake failure. `docker attach` does not work (the Hub uses the Windows
console). Verified commands: `help`, `uptime`, `enterMaintenanceMode <min>`,
`quit`.

### Files

| Path | What |
|---|---|
| `sc.sh` | The helper script |
| `Dockerfile` | Debian + Wine, no game files (builds in seconds) |
| `entrypoint.sh` | Patches, config generation, waits for DBs, starts the Hub |
| `docker-compose.yml` | MongoDB 2.6 + Redis + account rules + server |
| `docker-compose.prod.yml` | Override: databases on `127.0.0.1` for host networking setups |
| `scripts/` | Patches, `sync-game.sh`, `prepare-shared.sh`, `hub-console.sh` |

## Rules

- Non-commercial only; label a public server **"Unofficial Server"**.
- No game files in this repo — everyone uses their own Steam download.
- Use at your own risk (see Gaijin's notice of 09.10.2026).

## License

Scripts and configs: MIT (see `LICENSE`). Star Conflict game files, name
and assets belong to Gaijin/StarGem and are not covered by the MIT license.

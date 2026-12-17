# Star Conflict — Servidor Não Oficial em Docker

[English](README.md) · **Português**

Um servidor de Star Conflict para hospedar você mesmo: os programas de
servidor do próprio jogo rodam sob Wine num container, ao lado do MongoDB
e do Redis. Um único script, `./sc.sh`, baixa o jogo, configura, sobe e
mantém o servidor.

> [!IMPORTANT]
> Sem vínculo com a Gaijin. Em 9 de outubro de 2026 a Gaijin desligou os
> servidores oficiais do Star Conflict. O aviso deles, resumido:
>
> - você pode usar os arquivos de servidor, modificar o jogo e conectar em
>   servidores não oficiais;
> - **é proibido monetizar**; servidor público precisa se identificar como
>   **"Unofficial Server"**;
> - nunca digite os dados da sua conta Gaijin num servidor não oficial —
>   use qualquer login inventado (a conta é criada automaticamente).
>
> Texto completo em [star-conflict.com](https://star-conflict.com/ru/).
> Este repositório **não contém arquivos do jogo**: cada um baixa do Steam.

## Conteúdo

- [Início rápido](#início-rápido)
- [Requisitos](#requisitos)
- [Baixando os arquivos do jogo](#baixando-os-arquivos-do-jogo)
- [Conectando os jogadores](#conectando-os-jogadores)
- [Hospedagem: casa, rede local, VPS e nuvem](#hospedagem-casa-rede-local-vps-e-nuvem)
- [Configuração (`.env`)](#configuração-env)
- [Comandos do `sc.sh`](#comandos-do-scsh)
- [Fazendo alterações](#fazendo-alterações)
- [Depuração](#depuração)
- [Problemas comuns](#problemas-comuns)
- [Como funciona](#como-funciona)

## Início rápido

```bash
git clone https://github.com/Axelthebat/starconflict-community-edition-docker starconflict
cd starconflict
./sc.sh setup
```

O `setup` faz algumas perguntas e cuida do resto: acha ou baixa o jogo,
escreve o `.env`, compila a imagem e sobe o servidor. Depois:

```bash
./sc.sh status    # espere aparecer "services ready: 17/17" (1 a 3 minutos)
```

No cliente do jogo: escolha **server**, digite o endereço que o `setup`
mostrou, porta **3801**, e qualquer login/senha (a conta é criada no
primeiro login).

## Requisitos

- Linux x86_64 (recomendado; macOS ARM funciona com emulação, mais lento).
- Docker 24+ com o plugin compose.
- 4+ GB de RAM, ~20 GB de disco (12 GB do jogo + imagens + bancos).
- Uma conta Steam com o Star Conflict na biblioteca (é gratuito).
- **Kernel com `vsyscall=emulate`** — o MongoDB 2.6 (a única versão que o
  driver do jogo aceita) cai na hora sem isso em kernels atuais. O
  `./sc.sh check` testa e mostra a correção. Resumindo, no Debian/Ubuntu:

  ```bash
  echo 'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT vsyscall=emulate"' \
    | sudo tee /etc/default/grub.d/99-vsyscall.cfg
  sudo update-grub && sudo reboot
  ```

  Outras distros: adicione `vsyscall=emulate` em
  `GRUB_CMDLINE_LINUX_DEFAULT` no `/etc/default/grub`, regenere a
  configuração do grub e reinicie.

## Baixando os arquivos do jogo

O servidor precisa das pastas `cloud/`, `data/` e `sys_data/` da **mesma
versão do jogo** que os jogadores usam. Três jeitos:

1. **`./sc.sh download`** (recomendado, não precisa de interface gráfica).
   Usa o SteamCMD (instalado, ou automaticamente num container) e baixa
   ~12 GB em `./game`. Pede a senha do Steam e o código do Steam Guard uma
   vez; as próximas vezes reaproveitam a sessão. Rode de novo para
   atualizar o jogo.
2. **Instalação do Steam que já existe:** coloque em `GAME_DIR` no `.env` a
   pasta `star conflict` (ex.: `~/.steam/steam/steamapps/common/star conflict`).
   O `setup` acha sozinho. Sem cópia, sem disco extra.
3. **Cópia:** `./scripts/sync-game.sh "<pasta star conflict>"` copia só o
   que o servidor usa para `./game`.

Comando manual do SteamCMD, se precisar (também serve para jogadores
baixarem o cliente de Windows no Linux):

```bash
steamcmd +@sSteamCmdForcePlatformType windows +force_install_dir ~/starconflict \
  +login <login_steam> +app_update 212070 validate +quit
```

> Dica do Steam Guard: se o SteamCMD insistir em `Two-factor code mismatch`,
> digite tudo numa linha só no prompt `Steam>`, logo que aparecer um código
> novo: `login <usuário> <senha> <código>`.

## Conectando os jogadores

Tela de login do cliente:

| Onde o jogador está | Escolha | Endereço | Porta |
|---|---|---|---|
| No mesmo PC do servidor | **localhost** (ou **server** `127.0.0.1`) | — | 3801 |
| Na mesma rede de casa | **server** | IP local do servidor | **3801** |
| Pela internet | **server** | IP público/VPN do servidor | **3801** |

- A porta **3801** é a do LoadBalancer, onde o cliente faz login. A 3850 é
  o Hub (interno); um cliente apontado para a 3850 conecta mas dá "erro
  geral" depois de alguns segundos.
- O cliente precisa ser da mesma versão que os arquivos do servidor.
- Jogadores no Linux: o cliente de Windows funciona com Proton/Wine
  (Heroic, Lutris, "jogo não Steam" no Steam), abrindo `win64/game.exe`.

## Hospedagem: casa, rede local, VPS e nuvem

O `SERVER_HOST` no `.env` é o endereço que o servidor passa para os
clientes usarem no hangar e nas batalhas, então tem que ser o endereço que
os **jogadores** alcançam:

| Cenário | `SERVER_HOST` | Rede |
|---|---|---|
| Jogar no mesmo PC | `127.0.0.1` | nada a abrir |
| Rede local (LAN) | IP local do servidor | liberar as portas no firewall do servidor |
| Internet a partir de casa | IP público | redirecionar as portas no roteador |
| VPS / VM na nuvem | IP público da VM | liberar as portas no firewall do provedor |
| VPN (Tailscale, ZeroTier…) | IP da VPN do servidor | nada a abrir |

Portas para liberar/redirecionar, **TCP e UDP**:

| Portas | Serviço |
|---|---|
| `3801` (dentro de `3800–3830`) | LoadBalancer — login do cliente |
| `3800–3830` | outros serviços (Shard `3802`, Chat `3815`, …) |
| `3850` | Hub |
| `35000–35099` | batalhas (uma porta por batalha rodando) |
| `9000–9010` | portas reserva dos serviços |

Nunca exponha a `27017` (MongoDB), a `6379` (Redis) nem a `2222` (console
do Hub): elas ficam presas em `127.0.0.1` de propósito.

### Notas de nuvem (testado no Google Cloud)

- Use VM normal, **não spot/preemptível**: essas são apagadas quando o
  provedor as recolhe, junto com o jogo e o banco.
- Reserve um **IP estático**, senão o `SERVER_HOST` quebra ao reiniciar.
- e2-standard-4 (4 vCPU, 16 GB) fica confortável; 2 vCPU / 8 GB serve para
  poucos jogadores.
- A MTU da rede do Google é 1460: mantenha `DOCKER_MTU=1460` (o padrão).
  Com 1500, respostas grandes somem no caminho sem aviso.
- As imagens Debian 12 precisam do passo do `vsyscall=emulate` acima.
- Exemplo de regra de firewall (GCP):

  ```bash
  gcloud compute firewall-rules create sc-server-game --network=default \
    --direction=INGRESS --target-tags=sc-server --source-ranges=0.0.0.0/0 \
    --allow=tcp:3800-3830,udp:3800-3830,tcp:3850,udp:3850,tcp:35000-35099,udp:35000-35099,tcp:9000-9010,udp:9000-9010
  ```

### Atrás de proxy reverso / DNAT

Se o IP público está em outra máquina (VPS na frente de um servidor em
casa), faça DNAT das portas acima (TCP+UDP) para a máquina do jogo **e
SNAT/MASQUERADE** para o caminho de volta, com `SERVER_HOST` = IP público.
Sem o SNAT, as respostas da batalha saem pelo IP errado e o cliente
descarta.

## Configuração (`.env`)

O `./sc.sh setup` cria o arquivo; edite à mão e aplique com
`./sc.sh restart`.

| Variável | Padrão | Significado |
|---|---|---|
| `SERVER_HOST` | `127.0.0.1` | Endereço que os jogadores alcançam (ver [Hospedagem](#hospedagem-casa-rede-local-vps-e-nuvem)) |
| `SERVER_PORT` | `3850` | Porta do Hub (o jogador não digita) |
| `GAME_DIR` | `./game` | Pasta com os arquivos do jogo |
| `DOCKER_MTU` | `1460` | MTU da rede dos containers; não pode passar a do host |
| `SSH_PASSWD` | vazio = aleatória | Senha do console do Hub; curta, só letras e números |
| `PATCH_SECURITY` | `0` | Proteção de batalha de versões antigas; a 1.99.0.167303 não precisa |
| `MIN_ACCOUNT_RANK` | `0` | Rank mínimo de conta para todos (`0` = desligado) |
| `RULES_INTERVAL` | `30` | Segundos entre cada execução das regras de conta |

## Comandos do `sc.sh`

| Comando | O que faz |
|---|---|
| `setup` | Primeira configuração guiada (jogo, `.env`, compilação, subida) |
| `download [login]` | Baixa/atualiza o jogo com o SteamCMD |
| `check` | Confere Docker, kernel, arquivos do jogo e `.env` |
| `up` / `down` / `restart` | Sobe / para / reinicia |
| `status` | Containers, serviços prontos (17 = ok), endereço de login |
| `logs [nome]` | Acompanha logs: do container, ou `hub`, `lb`, `shard`, `auth`, `mm`, `dedi`, qualquer parte do nome |
| `console` | Console SSH do Hub (`help`, `uptime`, `enterMaintenanceMode 5`, `quit`) |
| `money <login> <créditos> [gs]` | Define créditos/GS de uma conta |
| `starter <créditos> [gs]` | Com quanto as contas **novas** começam |
| `grant <créditos> [gs]` | Sobe **todas** as contas para pelo menos esses valores |
| `items-x <fator>` | Multiplica itens e materiais de todas as contas |
| `rank <n>` | Rank mínimo de conta ("clearance") para todos, inclusive contas novas; `0` = desligado |
| `ships all\|default` | As 250 melhores naves de jogador (fabricáveis e premium primeiro) para todas as contas existentes; rode de novo para contas criadas depois / volta o pacote inicial à nave original |
| `shop cheap [n]` | Todos os preços da loja (créditos e GS, inclusive upgrades de evolução) para `n`, padrão 1; naves só se premium ou fabricável |
| `shop freecraft` | Todas as receitas de fabricação liberadas para todos, sem exigir nave/pesquisa, custo 0 |
| `shop caps <x>` | Limites de estoque de materiais × `x` (padrão 100) |
| `shop restore` | `store.xml` original (preços, receitas, limites) |
| `maxout` | Todas as contas: todos os materiais (e peças de receita como `ship_part_craft_*`, cabines) até o limite, sinergia máxima em todas as naves, reservas de sinergia livre e XP livre cheias. Daí em diante o serviço `rules` mantém os materiais cheios em todas as contas, inclusive as novas |
| `maxout off` | Para de reabastecer os materiais automaticamente |
| `unlock` / `unlock off` | Tudo para todas as contas, inclusive as novas, mantido pelo serviço `rules`: naves (250, as melhores primeiro), materiais, sinergia máxima, reservas de XP. Grava `rules.d/unlock.js`; as gravações conferem o campo `ver` da conta, então funciona com o servidor ligado. O jogador vê depois de relogar |
| `backup` / `restore <pasta>` | Cópia do banco em `./backups/` / restauração |
| `reset` | Apaga todas as contas e progresso (pergunta antes) |
| `debug on\|off` | Logs de protocolo do servidor de batalha |
| `build` | Recompila a imagem |

Os comandos que mexem em todas as contas (`grant`, `items-x`) fazem backup
antes e reiniciam o servidor, porque as contas online ficam na memória e
seriam regravadas com os valores antigos.

## Fazendo alterações

Os arquivos do jogo são montados no container (não copiados para a
imagem), então qualquer edição só precisa de `./sc.sh restart`, nunca de
recompilar.

### Economia e contas

- Um jogador: `./sc.sh money <login> 2000000000 500000000`.
- Todos: `./sc.sh grant …`, `./sc.sh items-x 2`.
- Jogadores novos: `./sc.sh starter 2000000000 500000000` edita o
  `cloud/data/starter_pack.xml` (o original fica como `.orig`). O arquivo
  também lista as naves iniciais (`<Vessel defName=…>`).
- Todas as naves: `./sc.sh ships all` coloca no pacote inicial todas as
  naves de jogador da versão do jogo (~330: todas as `Ship_Race…` e a
  primeira nave de cada linha de evolução — ST premium, Ellydium, Salyut,
  Helicon, UFO) para as contas novas, e coloca as que faltam direto em
  cada conta existente (`scripts/give-ships.js`, com o servidor parado e
  backup antes). `./sc.sh ships default` volta o pacote original; as naves
  já dadas ficam.
- Rank da conta ("clearance"): `./sc.sh rank 10`. O pacote inicial não
  consegue definir o rank, então o serviço `rules` (`scripts/rules.js`) sobe
  toda conta abaixo do mínimo a cada `RULES_INTERVAL` segundos; o jogador
  novo vê depois de relogar. Outras regras periódicas podem ir no
  `scripts/rules.js`.
- Mantenha valores ≤ 2.147.483.647: a interface do cliente pode mostrar
  números maiores errado.
- Qualquer outra coisa da conta: MongoDB em `127.0.0.1:27017`, banco
  `cosmosim_root`, coleção `accounts` (qualquer interface de MongoDB, ou
  `docker exec -it starconflict-mongo mongo cosmosim_root`). Campos úteis:
  `credits`, `goldCredits`, `tokenCredits`, `items[].amount`,
  `craftResources`, `vessels`, `accountRank`, `raceRep`, `premiumTill`.
  Pare o servidor antes (`docker compose stop sc-server`), senão a mudança
  pode ser sobrescrita.

### Alterando o início do jogo (resumo)

| O quê | Como mudar | Quem recebe | Desfazer |
|-------|------------|-------------|----------|
| Créditos / GS iniciais | `./sc.sh starter <créditos> <gs>` e depois `./sc.sh restart` | contas novas | `./sc.sh starter 0 0` |
| Créditos / GS para todo mundo agora | `./sc.sh grant <créditos> <gs>` (só aumenta, nunca diminui) | contas existentes | restaurar um backup |
| Saldo de um jogador | `./sc.sh money <login> <créditos> <gs>` | essa conta | rodar de novo |
| Naves | `./sc.sh ships all` (contas existentes) | contas que existem quando você roda | restaurar um backup |
| Clearance (rank da conta) | `./sc.sh rank <n>` | todos, a cada `RULES_INTERVAL` s | `./sc.sh rank 0` (para de subir; não diminui) |
| Inventário e materiais de fabricação | `./sc.sh items-x <fator>` | contas existentes, uma vez | restaurar um backup |
| Preços da loja | `./sc.sh shop cheap 1` | todos | `./sc.sh shop restore` |
| Fabricação grátis, todas as receitas, sem requisitos | `./sc.sh shop freecraft` | todos | `./sc.sh shop restore` |
| Limites de materiais | `./sc.sh shop caps 100` | todos | `./sc.sh shop restore` |
| Materiais cheios, sinergia máxima, reservas de XP | `./sc.sh maxout` (depois do `shop caps`) | contas existentes, uma vez | restaurar um backup |
| Materiais sempre cheios (contas novas também) | `./sc.sh maxout` (grava `rules.d/maxout.js`) | todos, a cada `RULES_INTERVAL` s; o jogador vê depois de relogar | `./sc.sh maxout off` |

Sempre rode `./sc.sh backup` antes: mudanças em contas existentes não têm
outro jeito de desfazer.

**Escolhendo suas próprias naves iniciais.** Edite à mão o
`<jogo>/cloud/data/starter_pack.xml`, uma linha por nave, e depois
`./sc.sh restart`:

```xml
<?xml version="1.0"?>
<StarterPack credits="2000000000" goldCredits="500000000" tokenCredits="0">
  <Vessel defName="Ship_Race1_M_T1" put_in_battle_slot="1" />
  <Vessel defName="Ship_Race1_L_T5_CraftUniq" />
  <Vessel defName="Ship_ST_Rank5" />
</StarterPack>
```

- Nomes das naves: `grep -o 'Vessel defName="Ship_[^"]*"' <jogo>/cloud/data/store.xml`.
  Naves fabricáveis têm `craftable="1"`, as pagas `isPremium="1"`. Ignore
  nomes com `_part` (peças) e `_Preset` (equipamentos). Linhas com
  `_Rank<N>` evoluem no jogo: dê o rank mais baixo.
- `put_in_battle_slot="1"` coloca a nave num slot de batalha; mantenha
  isso na nave inicial original.
- O pacote só vale quando a conta é **criada** (zerar o
  `starterPackGiven` não reenvia). Para dar naves escolhidas a contas
  existentes, pare o servidor e rode o `scripts/give-ships.js` com a sua
  lista (`only` limita a um login):

  ```bash
  ./sc.sh backup && docker compose stop sc-server
  docker exec starconflict-mongo mongo --quiet cosmosim_root --eval \
    "var ships=[\"Ship_Race1_L_T5_CraftUniq\",\"Ship_ST_Rank5\"]; var only=\"<login>\"; $(cat scripts/give-ships.js)"
  docker compose start sc-server
  ```

**Tamanho do pacote inicial.** Um pacote inicial com centenas de naves
travou a criação da conta (`Achievements.cpp … value != 0` no log do
shard, conta criada pela metade), e só a nave **base** de uma linha de
evolução pode ser dada (`only base upgradeable vessel can be given`; as
bases têm `evolutionMax`). Mantenha o pacote pequeno e dê as naves com
`./sc.sh ships all` depois que a conta existir.

**Limite de naves.** O Shard trava no login (`FixedArray … m_size <
TMaxSize` no log do shard) quando a conta tem naves demais: 327 travou,
250 funciona. O `ships all` para em 250, as melhores primeiro.

**Preços, receitas e limites** (`scripts/store-tool.py`, edita o
`cloud/data/store.xml`, o original fica como `store.xml.orig`):

- `<Item … price= basePrice= premiumPrice= basePremiumPrice=>`: preço na
  loja em créditos / GS. `<NodePrice credits= exp=>`: upgrades das naves
  de evolução.
- `<Blueprint isDefault= requiredShip= requiredNode=>` com linhas
  `<Ingr def= currency= count=>`: uma receita de fabricação e o custo
  (`currency="1"` = créditos). `recraftCredits` no `<Vessel>`: refabricar
  nave.
- `<Resource … playerStockLimit=>`: quanto de um material o jogador pode ter.
- Sinergia das naves: `VesselMaxLevel` / `VesselExpPerLevel` em
  `data/gamedata/shared/vessel_grades_progression.lua` (nível máximo pelo
  rank da nave); o `maxout` usa isso.

O servidor cobra os valores novos; o cliente continua **mostrando** os
preços e custos antigos, porque lê a cópia própria dos dados.

**Servidor e cliente usam as mesmas regras (`./sc.sh mods`).** As regras do
jogo ficam em `data/gamedata/*.lua`; os `cloud/data/*.xml` do servidor são
gerados a partir delas pela ferramenta do próprio jogo
(`DedicatedServer.exe -prepareSharedData`), e o cliente lê os mesmos lua. O
`scripts/mods.py` muda os lua (mais a configuração só do servidor), então
servidor e cliente não discordam mais:

Por padrão muda só o que os jogadores nunca leem (os lua do jogo ficam
idênticos aos dos jogadores, nada para instalar):
- todas as operações especiais (PvE) fixas; XP e créditos x3; mais loot;
  eventos e passe de batalha até 2030; vagas de batalha grátis, sem exigir patente

Com `--client-mods` (aí cada jogador precisa rodar `mods.py client`):
- fabricação: todas as receitas conhecidas, sem requisito de nave/pesquisa,
  cada ingrediente custa 1 (a checagem do jogo recusa 0); peças de nave 1
- limite de materiais 2.000.000.000; teto de créditos 2.000.000.000; tokens 1.000.000
- conquista de setores toda hora, 55 minutos

Servidor: ponha em `GAME_CLEAN` no `.env` uma cópia intocada do jogo
(`GAME_DIR=./game-clean ./sc.sh download` uma vez); `./sc.sh mods`
reconstrói o `GAME_DIR` a partir dela, aplica os mods e regenera os dados do
servidor (`./sc.sh mods off` = jogo puro, `./sc.sh mods status` = fingerprint).

Os jogadores aplicam os mesmos mods no jogo deles (Python 3), com o jogo fechado:

```bash
curl -fsSLo mods.py https://raw.githubusercontent.com/Axelthebat/starconflict-community-edition-docker/master/scripts/mods.py
python3 mods.py client "<pasta do jogo>"           # ou sem pasta: procura na sua home
python3 mods.py client "<pasta do jogo>" restore   # desfazer
```

Ele mostra uma fingerprint que tem que ser igual à do `./sc.sh mods status`.
Depois reinicie o jogo. "Verificar arquivos" da Steam ou uma atualização
do jogo desfaz.

### Matchmaker e bots

Tudo fica em `cloud/data/default_platform_config.lua` (detalhes no
`docs/matchmaking.md` do jogo). O servidor quase sempre está no modo de
pouca gente online (`queuesConfigLo`, `mm_lowOnlineLo = 250`): edite as
filas **Lo**.

- 1 jogador contra 7 bots: `special = { one_against_all = 1, botsCount = 7 }`.
- Bots por fila: `botsCount` no `special` da fila (0..31, tem prioridade
  sobre o global `cvars.mm_botsCount = 6`).
- Começar sozinho em qualquer modo: `minPlayers = 1` + `botsCount = N`.

### Dados do jogo (naves, loja, missões)

Os dados ficam em arquivos `.lua` que o cliente e o servidor de batalha
leem direto; os outros serviços leem `.xml` gerados a partir deles. Depois
de mudar **dados** em lua (não configs), gere de novo com o Mongo rodando:

```bash
./scripts/prepare-shared.sh
```

### Configurações por serviço

`cloud/data/*.cfg` (um por serviço, mais o `common.cfg` para todos).
Coloque suas mudanças no `*_local.cfg` correspondente, para atualizações
do jogo não apagarem. O `cloud.xml`, o `common_local.cfg` e o
`hub_local.cfg` são reescritos a cada subida a partir do `.env` — não
edite esses.

### Atualizando o jogo

```bash
./sc.sh download && ./sc.sh restart
```

Os jogadores precisam atualizar o cliente para a mesma versão.

## Depuração

### Está no ar?

`./sc.sh status` → `services ready: 17/17`. Se tiver menos depois de 3
minutos: leia `./sc.sh logs` e `./sc.sh logs hub`.

### Logs

Todos os logs dos serviços ficam dentro do container, em
`/opt/wineprefix/drive_c/users/root/AppData/Local/Targem/StarConflict/cloud/Hub/logs/`:

| Log | `./sc.sh logs …` | Procure aqui |
|---|---|---|
| `hub_<data>.log` | `hub` | serviços registrando, conexões de clientes |
| `*_loadbalancer_*.log` | `lb` | entrada do login |
| `*_authenticator_*.log` | `auth` | login/senha |
| `*_shard_*.log` | `shard` | contas, compras, banco de dados |
| `*_matchmaker_*.log` | `mm` | filas, criação de batalhas |
| `<data>/dediserver<N>.log` | `dedi` | uma batalha: mapa, modo, jogadores, porta |

Logs do cliente: `%LOCALAPPDATA%\Targem\StarConflict\logs\<data>\` no
Windows, o mesmo caminho dentro do prefixo Wine/Proton no Linux
(`drive_c/users/steamuser/AppData/Local/…` no Proton). O `game.net.log`
mostra cada conexão e pedido.

### Logs de protocolo da batalha

```bash
./sc.sh debug on     # as próximas batalhas gravam pacotes RakNet, snapshots e mensagens internas
./sc.sh logs dedi
./sc.sh debug off
```

### Gravação de rede

No host do servidor (o tráfego da batalha é cifrado pelo motor do jogo,
mas horários e tamanhos aparecem):

```bash
sudo tcpdump -Z root -i any -n -w login.pcap 'port 3801 or port 3850'
sudo tcpdump -Z root -i any -n -w battle.pcap 'udp portrange 35000-35099'
```

(O `-Z root` deixa o tcpdump gravar na sua pasta pessoal.)

### Banco de dados

```bash
docker exec -it starconflict-mongo mongo cosmosim_root
> db.accounts.find({}, {username:1, credits:1, goldCredits:1})
```

## Problemas comuns

| Sintoma | Causa → solução |
|---|---|
| `starconflict-mongo` reiniciando, código de saída **139** | Kernel sem emulação de vsyscall → [Requisitos](#requisitos) |
| Cliente: "erro geral" segundos depois de conectar | Porta errada: use **3801**, não 3850 |
| Cliente conecta e o login expira pela internet | MTU alta demais → `DOCKER_MTU=1460`, `docker compose down && ./sc.sh up` |
| Container do servidor reiniciando, última linha é um `patch …` | Versão antiga do repositório; esta avisa e continua. Atualize o repositório |
| `services ready` parado abaixo de 17 | `./sc.sh logs hub`; o Mongo está de pé? (`docker ps`) |
| `there is no my node in xml`, Hub reiniciando | O patch node-check não serve para esta versão → abra uma issue com a linha de versão do Hub |
| Entrar na batalha: "erro de rede" | Portas `35000–35099` (TCP+UDP) não liberadas/redirecionadas |
| Servidor de batalha cai ao começar, `.dmp` em `Hub/dediserver_exceptions/` | Tente `PATCH_SECURITY=1` (versões antigas) |
| `FailedToParse: 'cursor' option is required` / `InvalidNamespace: system.indexes` | MongoDB mais novo que 2.6 — só o `mongo:2.6` funciona |
| `int 3` / `0x80000003` quando um serviço sobe | Falta o patch addr-assert → veja `patch addr-assert` no `./sc.sh logs` |
| Mudança de dinheiro/itens não aparece | O jogador estava online → use `./sc.sh grant/items-x` ou reinicie e entre de novo |
| SteamCMD `No subscription` | Adicione o Star Conflict à biblioteca dessa conta Steam antes |

## Como funciona

- Os `.exe` do servidor são programas Windows de 32 bits. O Wine roda eles
  no container; o Hub sobe os outros 16 serviços listados em
  `cloud/data/cloud.xml` e, para cada batalha, um `DedicatedServer.exe`
  (`-cloudAddr … -hub <host>:3850 -gsid <sessão> -regionId 1`), que escuta
  em UDP `35000+` (RakNet, cifrado).
- O MongoDB e o Redis rodam nativos ao lado. O `mongod.exe` 2.6 que vem
  com o jogo cai sob Wine (`FileAllocator`, `file_allocator.cpp:92`), e o
  driver de 2015 do jogo precisa exatamente da 2.6: ele manda `aggregate`
  sem `cursor` (3.6+ → `FailedToParse`) e cria índices via
  `system.indexes` (4.2+ → `InvalidNamespace`).
- O entrypoint aplica pequenos patches nos `.exe` em tempo de execução
  (idempotentes, com padrões de ocorrência única; patch que não bate agora
  só avisa):
  - `patch-addr-assert.py`: o motor reserva um bloco de `VirtualAlloc` num
    endereço desalinhado e exige exatamente aquele endereço de volta, senão
    `int3`. O Wine arredonda para 64K, então todo `.exe` cairia; o patch
    troca esse `int3` por `nop`.
  - `patch-ssh-check.py`: pula uma falha falsa do autoteste
    `RSA_check_key` no `Hub.exe` sob Wine, para o console SSH escutar na 2222.
  - `patch-node-check.py`: pula a checagem "my node" do Hub via
    `gethostbyname(gethostname())`, que nunca enxerga o `SERVER_HOST` no Wine.
  - `patch-security-check.py` (só com `PATCH_SECURITY=1`): proteção para
    uma chamada nula na inicialização da criptografia do servidor de
    batalha, que versões antigas sofriam quando o endereço do nó não era local.
- Ele também reescreve o `cloud.xml` (endereço do nó =
  `SERVER_HOST:SERVER_PORT`), o `common_local.cfg` (endereços dos bancos) e
  o `hub_local.cfg` (console SSH) a cada subida, espera o MongoDB/Redis e
  sobe o Hub.

### Console do Hub

`./sc.sh console` (SSH em `127.0.0.1:2222`, senha do `SSH_PASSWD` ou
mostrada no `./sc.sh logs`). O SSH do Hub é de 2015; o script liga os
algoritmos antigos e tenta de novo quando dá a falha comum
`key bits do not match`. O `docker attach` não funciona (o Hub usa o
console do Windows). Comandos testados: `help`, `uptime`,
`enterMaintenanceMode <min>`, `quit`.

### Arquivos

| Caminho | O que é |
|---|---|
| `sc.sh` | O script auxiliar |
| `Dockerfile` | Debian + Wine, sem arquivos do jogo (compila em segundos) |
| `entrypoint.sh` | Patches, geração de configs, espera os bancos, sobe o Hub |
| `docker-compose.yml` | MongoDB 2.6 + Redis + regras de conta + servidor |
| `docker-compose.prod.yml` | Variação: bancos em `127.0.0.1` para quem usa rede do host |
| `scripts/` | Patches, `sync-game.sh`, `prepare-shared.sh`, `hub-console.sh` |

## Regras

- Só uso sem fins lucrativos; servidor público se identifica como
  **"Unofficial Server"**.
- Nenhum arquivo do jogo neste repositório — cada um usa o próprio
  download do Steam.
- Use por sua conta e risco (veja o aviso da Gaijin de 09.10.2026).

## Licença

Scripts e configs: MIT (veja `LICENSE`). Os arquivos, o nome e os recursos
do Star Conflict pertencem à Gaijin/StarGem e não são cobertos pela MIT.

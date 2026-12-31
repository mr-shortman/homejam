#!/bin/bash
# Tests setup.sh without containers and network: `docker` and `curl` are stand-ins, only `docker compose config` is the real one,
# where it exists. Looks at the .env that comes out, because everything else follows from it.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/bin"
real=$(command -v docker || true)

cat >"$work/bin/docker" <<EOF
#!/bin/bash
# What the script starts is written down, everything succeeds.
echo "docker \$*" >>"$work/calls"
case "\$*" in
  "compose version"*) echo 5.0.0 ;;
  "run "*"ls /data/homejam.db "*) if [[ -f data/homejam.db ]]; then echo /data/homejam.db; fi ;;
  "compose exec -T homejam python -c "*) if [[ -f "$work/conflict" ]]; then exit 1; fi ;;
  "compose logs --since "*) if [[ -f "$work/conflict" ]]; then echo "Homejam cannot start"; fi ;;
  "compose config"*) if [[ -n "$real" ]] && "$real" compose version >/dev/null 2>&1; then exec "$real" "\$@"; fi ;;
  "compose run "*" homejam_node fill /disk") [[ ! -f "$work/damaged" ]] || exit "\$(cat "$work/damaged")" ;;
  "compose ps --status running --quiet homejam") cat "$work/running" 2>/dev/null ;;
  "compose ps --status running"*) echo id ;;
  "ps -a -f label=com.docker.compose.project="*) cat "$work/other" 2>/dev/null ;;
  # A Traefik of somebody else, when the file with its arguments is there.
  "ps -q --filter publish=443") [[ ! -f "$work/arguments" ]] || echo 0a1b ;;
  "inspect 0a1b --format {{.Name}}"*) echo "/edge|/srv/edge|edge|traefik:v3.8 Traefik" ;;
  "inspect 0a1b --format {{range .Args}}"*) cat "$work/arguments" ;;
  "inspect 0a1b --format {{range \$name"*) echo "bridge few many " ;;
  "inspect 0a1b --format {{with index .NetworkSettings.Networks \"few\""*) echo 172.30.251.2 ;;
  "network inspect few --format {{.Internal}}"*) echo "false 1" ;;
  "network inspect many --format {{.Internal}}"*) echo "false 4" ;;
  "network inspect many --format {{range .IPAM"*) echo "172.20.0.0/16 fd00::/64 " ;;
  # A snapserver in a container, when the file with its folders is there.
  "ps -q") [[ ! -f "$work/snapserver" ]] || echo 5a5a ;;
  "inspect 5a5a --format {{.Name}}"*) echo "/speakers|music_default|ivdata/snapserver /usr/bin/snapserver " ;;
  "inspect 5a5a --format {{range .Mounts}}"*) cat "$work/snapserver" ;;
  "inspect 5a5a --format {{range \$name"*) echo "music_default " ;;
  "network inspect music_default"*) printf '%s\n' 172.31.0.0/16 fd01::/64 ;;
  "port 0a1b") echo "8443/tcp -> 0.0.0.0:443" ;;
  "compose logs --no-log-prefix homejam") echo '{"msg": "There is no account yet. Setup code for the first one: 0123abcd"}' ;;
esac
exit 0
EOF
cat >"$work/bin/curl" <<EOF
#!/bin/bash
# The API of a server without an account yet.
out="" method="" body="" previous=""
for argument in "\$@"; do
  case \$previous in -o) out=\$argument ;; -X) method=\$argument ;; --data-binary) body=\${argument#@} ;; esac
  previous=\$argument
done
echo "\$method \${!#}" >>"$work/requests"
if [[ \${!#} == */api/nodes ]]; then cp "\$body" "$work/new-node"; fi
case "\$method \${!#}" in
  "GET "*/api/auth/status) echo '{"setup_required":true}' >"\$out" ;;
  "POST "*/api/auth/app-login) echo '{"token":"ba_app","user":{"username":"anna"}}' >"\$out" ;;
  "POST "*/api/bridges) echo '{"id":1,"online":false,"token":"bb_new"}' >"\$out" ;;
  "POST "*/api/analyzers) echo '{"id":1,"online":false,"token":"bn_new"}' >"\$out" ;;
  "POST "*/api/nodes) echo '{"id":1,"token":"bd_new"}' >"\$out" ;;
  "GET "*/api/bridges) echo '[{"id":1,"online":true}]' >"\$out" ;;
  "GET "*github*) exit 22 ;;
  " "*)
    if [[ \$* == *codeload.github.com* ]]; then cp "$work/release.tar.gz" "\$out"; exit; fi
    exit 22 ;;
  *) echo '{}' >"\$out" ;;
esac
printf 200
EOF
printf '#!/bin/bash\nexit 0\n' >"$work/bin/sleep"
printf '#!/bin/bash\necho "1.1.1.1 via 192.168.7.1 dev eth0 src 192.168.7.20 uid 1000"\n' >"$work/bin/ip"
printf '#!/bin/bash\n[[ "$*" == *ufw* ]]\n' >"$work/bin/systemctl"
chmod +x "$work"/bin/*
# A login of its own, so that nothing of this computer decides.
export PATH="$work/bin:$PATH" LANG=C NO_COLOR=1 HOME="$work" HOMEJAM_ANDROID=false

name="" folder=""
begin() {
  name=$1 folder=$work/$2
  mkdir "$folder"
  cp -R "$root"/compose*.yaml "$root/setup.sh" "$root/docker" "$folder/"
  : >"$work/calls"; : >"$work/requests"; : >"$work/running"
  cd "$folder"
}
# Without a terminal the answers come from stdin.
setup() { setsid -w ./setup.sh "$@" >"$work/output" 2>&1; }
fail() { echo "FAILED: $name: $1" >&2; echo "--- output" >&2; cat "$work/output" >&2; echo "--- .env" >&2; sed -E '/^(DATABASE_URL|POSTGRES_PASSWORD|SESSION_SECRET)=/d' .env >&2 || true; exit 1; }
has() { grep -qxF -- "$1" .env || fail "missing in .env: $1"; }
lacks() { if grep -q -- "$1" .env; then fail "should not be in .env: $1"; fi; }
shows() { grep -qF -- "$1" "$work/output" || fail "not shown: $1"; }

begin "try it out" local
ACCESS=local HOMEJAM_PORT=8055 setup server --yes </dev/null || fail "exit code"
has PUBLIC_URL=http://localhost:8055
has HOMEJAM_PORT=8055
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml
shows "http://localhost:8055/setup#0123abcd"
[[ $(stat -c %a .env) == 600 ]] || fail ".env can be read by others"
[[ $(sed -n 's/^SESSION_SECRET=//p' .env) =~ ^[0-9a-f]{64}$ ]] || fail "no secret"
[[ $(sed -n 's/^POSTGRES_PASSWORD=//p' .env) =~ ^[0-9a-f]{64}$ ]] || fail "no database password"
shows "The server runs"
cp .env before
setup server --yes </dev/null || fail "second run"
cmp -s .env before || fail "a second run changes .env"

if DATABASE_URL=postgresql://user:hidden@other/db setup server --yes </dev/null; then fail "changes databases"; fi
shows "leave the library behind"
cmp -s .env before || fail "changed database settings"
setup status || fail "status"
shows "local PostgreSQL"

echo id >"$work/running"
setup backup now --yes || fail "backup"
grep -q -- '--exclude=data/postgres' "$work/calls" || fail "includes live PostgreSQL in a backup"

name="change to a domain, own lines stay"
printf '# mine\nCOMPOSE_FILE=compose.yaml:mine.yaml\nOWN=1\n' >>.env
sed -i '/^COMPOSE_FILE=compose.yaml:compose.postgres.yaml$/d' .env
cp compose.music.yaml mine.yaml
echo id >"$work/running"
IMPORT_FOLDER=/tmp IMPORT_USER=anna ACCESS=caddy PUBLIC_URL=Music.Example.com/ setup server --yes </dev/null || true
: >"$work/running"
# The ports 80 and 443 may be taken on this computer; then the script stops on purpose.
if ! grep -q "in use" "$work/output"; then
  has PUBLIC_URL=https://music.example.com
  has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:mine.yaml:compose.caddy.yaml:compose.music.yaml
  has IMPORT_USER=anna
fi
has "# mine"
has OWN=1

begin "external database" external
DATABASE_URL='postgresql://user:hidden@db.example.com:5432/library?sslmode=require' ACCESS=local setup server --yes || fail "external"
has COMPOSE_FILE=compose.yaml
lacks POSTGRES_PASSWORD
setup status || fail "status"
shows "external PostgreSQL (db.example.com:5432)"
if grep -q hidden "$work/output"; then fail "shows the password"; fi
if DATABASE_URL= setup server --yes; then fail "switches to local"; fi
mkdir -p data/backups
touch data/backups/latest.db
tar cf "$work/external.tar" .env data/backups/latest.db
if setup restore "$work/external.tar" --yes; then fail "empties the external database without asking"; fi
shows "needs confirmation"
if grep -q set-aside "$work/calls"; then fail "empties the database"; fi
printf 'y\n' | setup restore "$work/external.tar" || fail "restore with confirmation"
grep -q 'homejam.restore set-aside' "$work/calls" || fail "no copy of external database"

begin "restore elsewhere" elsewhere
setup restore "$work/external.tar" --yes || fail "restore on a new computer"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml
lacks DATABASE_URL
if grep -q set-aside "$work/calls"; then fail "empties the source database"; fi

begin "restore from before PostgreSQL" legacy
mkdir -p data/backups
touch data/backups/latest.db
printf '%s\n' COMPOSE_FILE=compose.yaml PUBLIC_URL=http://localhost:8000 HOMEJAM_VERSION=old "SESSION_SECRET=$(printf 'a%.0s' {1..64})" >.env
tar cf "$work/legacy.tar" .env data/backups/latest.db
rm .env
setup restore "$work/legacy.tar" --yes || fail "legacy restore"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml
lacks HOMEJAM_VERSION

begin "music folders" folders
mkdir "$work/one" "$work/two songs"
ACCESS=local MUSIC_FOLDER="$work/one" MUSIC_FOLDER_2= MUSIC_FOLDER_3="$work/two songs" LIBRARY_FOLDER="$work/one" setup server --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.folders.yaml:compose.library.yaml
has "MUSIC_FOLDER=$work/one"
grep -q "^MUSIC_FOLDER_2=.*two songs" .env || fail "the second folder does not move up"
lacks MUSIC_FOLDER_3
if [[ -n $real ]] && "$real" compose version >/dev/null 2>&1; then
  "$real" compose config >"$work/output"
  shows "MUSIC_FOLDERS: /music/1=$work/one;/music/2=$work/two"
fi
cp .env before
setup server --yes </dev/null || fail "second run"
cmp -s .env before || fail "a second run changes .env"
echo id >"$work/running"
setup backup now --yes || fail "backup with a separate library"
grep -q -- '--exclude=data/postgres .* -cf - .env data library$' "$work/calls" || fail "wrong folders in archive"
grep -Fq -- '--exclude=library/before-[0-9]' "$work/calls" || fail "old songs in archive"
setup restore "$work/legacy.tar" --yes || fail "restore into a separate library"
grep -q -- '--exclude=data/postgres --transform=.*library' "$work/calls" || fail "wrong folders on restore"
: >"$work/running"
MUSIC_FOLDER= MUSIC_FOLDER_2= LIBRARY_FOLDER= setup server --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml
lacks MUSIC_FOLDER
if ACCESS=local MUSIC_FOLDER=/nowhere/else setup server --yes </dev/null; then fail "takes a folder that does not exist"; fi

begin "database and music on two disks" disks
ACCESS=local HOMEJAM_DATA="$work/ssd/" HOMEJAM_MEDIA="$work/hdd" setup server --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.media.yaml
has "HOMEJAM_DATA=$work/ssd"
has "HOMEJAM_MEDIA=$work/hdd"
if grep -q relocate "$work/calls"; then fail "moves something in a new installation"; fi
if [[ -n $real ]] && "$real" compose version >/dev/null 2>&1; then
  "$real" compose config >"$work/output"
  shows "MEDIA_DIR: /media"
  shows "source: $work/hdd"
fi
cp .env before
setup server --yes </dev/null || fail "second run"
cmp -s .env before || fail "a second run changes .env"
if HOMEJAM_MEDIA="$work/ssd/music" setup move --yes </dev/null; then fail "takes a folder in the other one"; fi
cmp -s .env before || fail "a failed move changes .env"

name="move a library to two disks"
printf '%s\n' COMPOSE_FILE=compose.yaml PUBLIC_URL=http://localhost:8000 "SESSION_SECRET=$(printf 'a%.0s' {1..64})" >.env
mkdir data
HOMEJAM_DATA="$work/new ssd" setup move --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.media.yaml
has "HOMEJAM_DATA='$work/new ssd'"
# Nobody asked for another place for the music.
has HOMEJAM_MEDIA=./data
sed -n 's/.*homejam.relocate \([a-z]*\) .*/\1/p; s/^docker compose stop.*/stop/p' "$work/calls" | tr '\n' ' ' >"$work/output"
shows "size copy stop finish accept "
grep -q 'compose stop homejam postgres' "$work/calls" || fail "moves a running database"
[[ ! -e .env.before-move ]] || fail "the old settings stay"
HOMEJAM_DATA=./data HOMEJAM_MEDIA=./data setup move --yes </dev/null || fail "back"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml
lacks HOMEJAM_

begin "own proxy" proxy
ACCESS=proxy PUBLIC_URL=music.example.com PROXY_NETWORK=net TRUSTED_PROXIES=172.30.251.2 setup server --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.proxy.yaml
has TRUSTED_PROXIES=172.30.251.2
ACCESS=host PUBLIC_URL=music.example.com DOWNLOAD_PAUSE_S=9 setup server --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml
has DOWNLOAD_PAUSE_S=9
lacks PROXY_NETWORK
shows "http://127.0.0.1:"

begin "Traefik that runs already" traefik
printf '%s\n' --providers.docker=true --entrypoints.web.address=:8080 --entrypoints.secure.address=:8443 --certificatesresolvers.le.acme.tlschallenge=true >"$work/arguments"
ACCESS=traefik PUBLIC_URL=music.example.com setup server --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.proxy.yaml:compose.traefik-labels.yaml
has PROXY_NETWORK=many
has TRUSTED_PROXIES=172.20.0.0/16,fd00::/64
has TRAEFIK_HOST=music.example.com
has TRAEFIK_ENTRYPOINT=secure
has TRAEFIK_CERTRESOLVER=le
shows "Traefik leads to Homejam"
cp .env before
setup server --yes </dev/null || fail "second run"
cmp -s .env before || fail "a second run changes .env"
PROXY_NETWORK=few TRAEFIK_CERTRESOLVER= setup server --yes </dev/null || fail "exit code"
has TRUSTED_PROXIES=172.30.251.2
lacks TRAEFIK_CERTRESOLVER

name="Traefik without labels"
printf '%s\n' --providers.file.filename=/routes.yaml --entrypoints.secure.address=:8443 >"$work/arguments"
setup server --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.proxy.yaml
shows "entryPoints: [secure]"
shows "url: http://homejam:8000"

name="Traefik is gone"
printf '%s\n' --providers.docker=true --entrypoints.secure.address=:8443 >"$work/arguments"
ACCESS=traefik setup server --yes </dev/null || fail "exit code"
rm "$work/arguments"
if setup server --yes </dev/null; then fail "replaces it without a question"; fi
shows "does not run"
ACCESS=host setup server --yes </dev/null || fail "exit code"
lacks TRAEFIK_
lacks TRUSTED_PROXIES

begin "wrong address" wrong
if ACCESS=host PUBLIC_URL=http://music.example.com setup server --yes </dev/null; then fail "accepts http"; fi
shows "no https address"

begin "example as .env" example
cp "$root/.env.example" .env
ACCESS=host PUBLIC_URL=music.example.com setup server --yes </dev/null || fail "exit code"
lacks change-me
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml
[[ $(grep -c ^PUBLIC_URL= .env) == 1 ]] || fail "PUBLIC_URL twice"

begin "everything on one computer, one login" all
ACCESS=local HOMEJAM_PORT=8056 ADMIN_USER=anna ADMIN_PASSWORD='a "b\ c1234' setup server --yes </dev/null || fail "exit code"
shows 'The account "anna" is the admin'
if [[ $(uname -s) == Linux ]]; then
  ADMIN_USER=anna ADMIN_PASSWORD=x LOCAL_OUTPUT=default LOCAL_NAME="Big stereo" SNAPSERVER=localhost setup bridge --yes </dev/null || fail "bridge"
  has BRIDGE_TOKEN=bb_new
  has "LOCAL_NAME='Big stereo'"
  has SERVER_URL=http://localhost:8056
  has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.bridge.yaml:compose.bridge-sound.yaml
  has SNAPSERVER=localhost

  name="snapserver in a container"
  printf '%s\n' "/etc/snapserver.conf|/srv/snap/snapserver.conf" "/tmp|/srv/snap/tmp" "/tmp/fifos|/srv/fifos" >"$work/snapserver"
  setup bridge --yes </dev/null || fail "bridge"
  has SNAPSERVER=192.168.7.20
  lacks SNAPSERVER_FIFO
  shows "sudo ufw allow from 172.31.0.0/16"
  SNAPSERVER=localhost setup bridge --yes </dev/null || fail "bridge"
  shows "nothing plays. Take 192.168.7.20"
  SNAPSERVER_FIFO=/tmp/fifos/homejam/ setup bridge --yes </dev/null || fail "bridge"
  has SNAPSERVER_FIFO=/tmp/fifos/homejam
  has SNAPSERVER_FIFO_HOST=/srv/fifos/homejam
  has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.bridge.yaml:compose.bridge-sound.yaml:compose.bridge-fifo.yaml
  if grep -qF 172.31.0.0 "$work/output"; then fail "a FIFO needs no firewall rule"; fi
  cp .env before
  setup bridge --yes </dev/null || fail "second run"
  cmp -s .env before || fail "a second run changes .env"
  SNAPSERVER_FIFO=/srv/other setup bridge --yes </dev/null || fail "bridge"
  shows "- /srv/other:/srv/other"
  lacks SNAPSERVER_FIFO
  lacks compose.bridge-fifo.yaml
  rm "$work/snapserver"
fi
grep -q "POST .*/api/auth/logout" "$work/requests" || fail "the login of the script stays"
if [[ $(uname -m) == x86_64 ]]; then
  # A given token needs no login.
  ANALYZER_TOKEN=bn_given DEVICE=cpu setup analyzer --yes </dev/null || true
  if ! grep -q "GB free" "$work/output"; then
    has ANALYZER_TOKEN=bn_given
    has ANALYZER_SERVER_URL=http://homejam:8000
  fi
fi

begin "a node on another computer" node
mkdir "$work/disk"
SERVER_URL=music.example.com ADMIN_USER=anna ADMIN_PASSWORD=secret NODE_NAME=Attic NODE_PLACE="Mum's \"attic\"" NODE_FOLDER="$work/disk/" BACKUP_MAX_GB=200 setup node --yes </dev/null || fail "exit code"
has COMPOSE_FILE=compose.node.yaml
has SERVER_URL=https://music.example.com
has NODE_TOKEN=bd_new
has "NODE_FOLDER=$work/disk"
has BACKUP_MAX_GB=200
has LOAD_MUSIC=true
[[ $(cat "$work/new-node") == '{"name":"Attic","place":"Mum'"'"'s \"attic\""}' ]] || fail "the server does not hear of the place"
lacks NODE_PLACE
grep -q "POST .*/api/auth/logout" "$work/requests" || fail "the login of the script stays"
if [[ -n $real ]] && "$real" compose version >/dev/null 2>&1; then
  "$real" compose config >"$work/output"
  shows "SERVER_URL: https://music.example.com"
  shows "source: $work/disk"
fi
cp .env before
setup node --yes </dev/null || fail "second run"
cmp -s .env before || fail "a second run changes .env"
LOAD_MUSIC=false setup node --yes </dev/null || fail "without music"
has LOAD_MUSIC=false
setup node --yes </dev/null || fail "third run"
has LOAD_MUSIC=false
if NODE_FOLDER=relative setup node --yes </dev/null; then fail "takes a relative path"; fi
has KEEP_MUSIC=false
lacks compose.node-caddy.yaml
KEEP_MUSIC=all MUSIC_MAX_GB=300 NODE_PROXY=caddy NODE_PUBLIC_URL=songs.example.com setup node --yes </dev/null || fail "with songs"
has COMPOSE_FILE=compose.node.yaml:compose.node-caddy.yaml
has NODE_PUBLIC_URL=https://songs.example.com
has MUSIC_MAX_GB=300
if [[ -n $real ]] && "$real" compose version >/dev/null 2>&1; then
  "$real" compose config >"$work/output"
  shows "NODE_PUBLIC_URL: https://songs.example.com"
  shows "KEEP_MUSIC: all"
fi
mkdir -p "$work/old-server/audio"
NODE_PROXY=own EXISTING_MUSIC="$work/old-server" setup node --yes </dev/null || fail "with a proxy of its own"
has COMPOSE_FILE=compose.node.yaml:compose.node-library.yaml:compose.node-port.yaml
has KEEP_MUSIC=all
shows "http://127.0.0.1:8090"
if [[ -n $real ]] && "$real" compose version >/dev/null 2>&1; then
  "$real" compose config >"$work/output"
  shows "source: $work/old-server"
fi
if EXISTING_MUSIC="$work/disk" setup node --yes </dev/null; then fail "takes a folder without music"; fi
if NODE_PUBLIC_URL=http://songs.example.com setup node --yes </dev/null; then fail "takes an address without HTTPS"; fi
KEEP_MUSIC=false EXISTING_MUSIC="" setup node --yes </dev/null || fail "without songs again"
has COMPOSE_FILE=compose.node.yaml
sed -i '/^NODE_TOKEN=/d' .env
ADMIN_USER=anna ADMIN_PASSWORD=secret setup node --yes </dev/null || fail "without a place"
shows "Without a place the node counts as standing next to the server"

name="a node next to its server"
ACCESS=local HOMEJAM_PORT=8056 setup server --yes </dev/null || fail "exit code"
has NODE_SERVER_URL=http://homejam:8000
if NODE_FOLDER="$PWD/data/backup" setup node --yes </dev/null; then fail "puts the backup into the data"; fi

name="songs for a node on a disk"
mkdir "$work/usb"
echo id >"$work/running"
: >"$work/calls"
setup disk-for-node "$work/usb" --yes </dev/null || fail "does not write"
grep -q -- "-v $work/usb:/disk homejam -m homejam.node_disk write /disk" "$work/calls" || fail "does not mount the disk"
DISK_FOLDER="$work/usb" setup disk-for-node --yes </dev/null || fail "ignores the variable"
if setup disk-for-node "$work/nothing" --yes </dev/null; then fail "writes without a disk"; fi
shows "Is the disk mounted?"
if setup disk-for-node "$PWD/data" --yes </dev/null; then fail "writes into the data"; fi
ln -s "$PWD" "$work/usb/music"
if setup disk-for-node "$work/usb" --yes </dev/null; then fail "follows a link on the disk"; fi
rm "$work/usb/music"
if KEEP_MUSIC=false setup node --yes </dev/null && setup fill-node "$work/usb" --yes </dev/null; then fail "fills a node that keeps no songs"; fi
shows "This node keeps no songs"
NODE_FOLDER="$work/node" KEEP_MUSIC=all setup node --yes </dev/null || fail "node with songs"
: >"$work/calls"
# A relative path means the folder the user is in.
(cd "$work" && setsid -w "$folder/setup.sh" fill-node usb --yes >"$work/output" 2>&1 </dev/null) || fail "does not fill"
grep -q -- "-v $work/usb:/disk:ro node python -m homejam_node fill /disk" "$work/calls" || fail "does not read the disk"
grep -q "compose restart node" "$work/calls" || fail "does not start the node again"
echo 3 >"$work/damaged"
setup fill-node "$work/usb" --yes </dev/null || fail "stops because of some damaged songs"
shows "Some songs are damaged"
echo 1 >"$work/damaged"
if setup fill-node "$work/usb" --yes </dev/null; then fail "hides an error of the node"; fi
rm "$work/damaged"

name="restore from a node"
echo id >"$work/running"
if setup restore node --yes </dev/null; then fail "goes on without a node"; fi
shows "No node is connected"
: >"$work/running"
mkdir -p "$work/backup/keys"
if BACKUP_KEY=x setup restore "$work/backup" --yes </dev/null; then fail "takes a folder without backups"; fi
shows "This folder has no backups of a node"
touch "$work/backup/config"
BACKUP_KEY=x setup restore "$work/backup" --yes </dev/null || true
shows "Restore from a node"
grep -q 'compose run .*--cap-add DAC_OVERRIDE .*homejam.restore apply' "$work/calls" || fail "apply lacks the server network or permissions"
grep -q 'compose up -d --wait postgres' "$work/calls" || fail "apply without PostgreSQL"
# It belongs to the user of the node, so only the container can look into it.
chmod 0 "$work/backup"
BACKUP_KEY=x setup restore "$work/backup" --yes </dev/null || true
chmod 700 "$work/backup"
shows "Restore from a node"

begin "from before setup.sh" old
printf 'PUBLIC_URL=https://music.example.com\nSESSION_SECRET=%s\nBRIDGE_TOKEN=bb_old\n' "$(printf 'a%.0s' {1..64})" >.env
setup status </dev/null || fail "exit code"
has COMPOSE_FILE=compose.yaml:compose.bridge.yaml

echo SERVER_URL=https://music.example.com >>.env
mkdir -p data release/scripts
touch data/homejam.db
cp -R compose*.yaml setup.sh docker "$root/.env.example" "$root/README.md" release/
cp "$root/scripts/backup.sh" release/scripts/
tar czf "$work/release.tar.gz" release
rm compose.postgres.yaml
setup start --yes || fail "upgrade on start"
shows "Converting homejam.db"
[[ -f compose.postgres.yaml ]] || fail "no database overlay"
touch "$work/conflict"
if setup start --yes; then fail "ignores a failed takeover"; fi
shows "previous HOMEJAM_VERSION"
rm "$work/conflict"
has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.bridge.yaml
grep -q 'pull --policy always' "$work/calls" || fail "uses the old image"
cp .env before
setup update-images --yes || fail "update"
cmp -s .env before || fail "update changes password"

name="comments behind values"
printf 'COMPOSE_FILE=compose.yaml:compose.bridge.yaml   # by hand\nPUBLIC_URL=http://localhost:8000\nBRIDGE_TOKEN=bb_x\nSERVER_URL=http://localhost:8000\nSESSION_SECRET=%s\n' "$(printf 'a%.0s' {1..64})" >.env
ANALYZER_TOKEN=bn_given DEVICE=cpu setup analyzer --yes </dev/null || true
if ! grep -qE "GB free|this processor" "$work/output"; then has COMPOSE_FILE=compose.yaml:compose.postgres.yaml:compose.bridge.yaml:compose.analyzer.yaml; fi

name="another installation of the same name"
if [[ -n $real ]]; then
  echo /home/anna/old >"$work/other"
  if setup start --yes </dev/null; then fail "replaces it"; fi
  shows /home/anna/old
  rm "$work/other"
fi

begin "questions in German" questions
# 1: this computer, two folders, no more settings, link instead of an account, no speakers, no analyzer
printf '%s\n' 1 "" "" n n n n | HOMEJAM_PORT=8057 setup server --lang de || fail "exit code"
shows "Wie willst du Homejam erreichen?"
shows "Fertig"
has PUBLIC_URL=http://localhost:8057
if setup server </dev/null; then fail "goes on without an answer"; fi

echo "setup.sh: all tests passed"

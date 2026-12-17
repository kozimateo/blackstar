#!/usr/bin/env bash
# Suite base installer. Idempotent: safe to run again after every update.
#
#   1. Upload suite.zip to Oracle Cloud Shell, copy it to the VM and unzip it:
#        scp suite.zip ubuntu@<vm-ip>:~ && ssh ubuntu@<vm-ip>
#        unzip -o suite.zip && cd suite
#   2. sudo bash deploy/install-base.sh
#   3. sudo nano /opt/suite/.env   (set DOMAIN, optional keys)   then: sudo bash deploy/install-base.sh again
#
# Installs: Python venv, PostgreSQL 16 + PostGIS, Redis, GDAL, Caddy site block, systemd services + timers.
# Never prints secrets. Never touches other sites in the Caddyfile except adding one `import` line.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BASE=/opt/suite
APP=$BASE/app
ENVF=$BASE/.env
log() { printf '\033[1;33m[suite]\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[suite] %s\033[0m\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run with sudo"
command -v apt-get >/dev/null || die "this installer supports Ubuntu/Debian (apt). Oracle Linux: ask for install-base-ol.sh"

. /etc/os-release
CODENAME=${VERSION_CODENAME:-jammy}
export DEBIAN_FRONTEND=noninteractive

# ---------- packages ----------
log "packages"
apt-get update -qq
apt-get install -y -qq ca-certificates curl gnupg lsb-release rsync unzip openssl >/dev/null
if [ ! -f /etc/apt/sources.list.d/pgdg.list ]; then
  install -d /usr/share/postgresql-common/pgdg
  curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc
  echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt ${CODENAME}-pgdg main" \
    > /etc/apt/sources.list.d/pgdg.list
  apt-get update -qq
fi
apt-get install -y -qq postgresql-16 postgresql-16-postgis-3 redis-server gdal-bin libgdal-dev >/dev/null

PY=python3
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
  log "python3 is older than 3.11; installing python3.12"
  apt-get install -y -qq software-properties-common >/dev/null
  add-apt-repository -y ppa:deadsnakes/ppa >/dev/null
  apt-get update -qq
  apt-get install -y -qq python3.12 python3.12-venv python3.12-dev >/dev/null
  PY=python3.12
else
  apt-get install -y -qq python3-venv python3-dev >/dev/null
fi

if ! command -v caddy >/dev/null; then
  log "installing Caddy"
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -qq && apt-get install -y -qq caddy >/dev/null
fi

# ---------- user, folders, code ----------
log "user and folders"
id suite >/dev/null 2>&1 || useradd --system --home "$BASE" --shell /usr/sbin/nologin suite
install -d -o suite -g suite -m 750 "$BASE" "$BASE/data" "$BASE/data/archive"
install -d -m 755 "$APP"
# Keep private data excluded. Check every required table before changing the app.
public_tables=(
  engines/mirrorgap/data/chp.json
  engines/profitshift/data/cit_rates.json
  engines/profitshift/data/lists.json
)
for table in "${public_tables[@]}"; do
  [ -s "$SRC/$table" ] && [ ! -L "$SRC/$table" ] || { echo "Missing public table: $table" >&2; exit 1; }
  "$PY" -m json.tool "$SRC/$table" >/dev/null || exit 1
done
rsync -a --delete --exclude '.git' --exclude 'data/' --exclude '__pycache__' --exclude '.env' --exclude '.pytest_cache' "$SRC/" "$APP/"
for table in "${public_tables[@]}"; do
  install -D -m 0640 -o root -g suite "$SRC/$table" "$APP/$table"
done
chown -R root:suite "$APP" && chmod -R g+rX,o-rwx "$APP"

# ---------- .env (created once; never printed) ----------
if [ ! -f "$ENVF" ]; then
  log "creating $ENVF (edit it yourself: sudo nano $ENVF)"
  install -m 600 -o suite -g suite "$SRC/deploy/env.example" "$ENVF"
fi
chmod 600 "$ENVF"; chown suite:suite "$ENVF"
getenv() { grep -E "^$1=" "$ENVF" | tail -1 | cut -d= -f2- ; }
setenv() { # set KEY=VALUE without echoing the value
  if grep -qE "^$1=" "$ENVF"; then
    tmp=$(mktemp); awk -v k="$1" -v v="$2" 'BEGIN{FS=OFS="="} $1==k{print k"="v; next} {print}' "$ENVF" > "$tmp"
    cat "$tmp" > "$ENVF"; rm -f "$tmp"
  else printf '%s=%s\n' "$1" "$2" >> "$ENVF"; fi
}

# ---------- Postgres ----------
log "postgres"
systemctl enable --now postgresql >/dev/null
if [ -z "$(getenv DATABASE_URL)" ]; then
  DBPW=$(openssl rand -hex 24)
  sudo -u postgres psql -qtAc "SELECT 1 FROM pg_roles WHERE rolname='suite'" | grep -q 1 \
    && sudo -u postgres psql -qc "ALTER ROLE suite PASSWORD '$DBPW'" >/dev/null \
    || sudo -u postgres psql -qc "CREATE ROLE suite LOGIN PASSWORD '$DBPW'" >/dev/null
  setenv DATABASE_URL "postgresql+psycopg://suite:${DBPW}@127.0.0.1:5432/suite"
  unset DBPW
fi
sudo -u postgres psql -qtAc "SELECT 1 FROM pg_database WHERE datname='suite'" | grep -q 1 \
  || sudo -u postgres createdb -O suite suite
sudo -u postgres psql -q -d suite -c "CREATE EXTENSION IF NOT EXISTS postgis" >/dev/null

# ---------- Redis (local only) ----------
log "redis"
sed -i 's/^#\?\s*bind .*/bind 127.0.0.1 ::1/' /etc/redis/redis.conf
systemctl enable --now redis-server >/dev/null
systemctl restart redis-server

# ---------- Python venv ----------
log "python venv"
[ -x "$BASE/venv/bin/python" ] || $PY -m venv "$BASE/venv"
"$BASE/venv/bin/pip" install -q --upgrade pip wheel
"$BASE/venv/bin/pip" install -q -r "$APP/requirements.txt"
chown -R root:suite "$BASE/venv" && chmod -R g+rX,o-rwx "$BASE/venv"

# ---------- migrations ----------
log "database migrations"
( cd "$APP" && sudo -u suite env SUITE_ENV="$ENVF" "$BASE/venv/bin/python" -m cli migrate )

# ---------- port ----------
PORT=$(getenv SUITE_PORT); PORT=${PORT:-8090}
if ss -ltnH "sport = :$PORT" | grep -q . && ! systemctl is-active --quiet suite-web; then
  for p in $(seq 8091 8199); do ss -ltnH "sport = :$p" | grep -q . || { PORT=$p; break; }; done
  log "port in use; using $PORT"
  setenv SUITE_PORT "$PORT"
fi

# ---------- systemd ----------
log "firewall (Oracle Cloud images block 80/443 inside the VM)"
if command -v iptables >/dev/null && iptables -S INPUT 2>/dev/null | grep -q -- '-j REJECT'; then
  for port in 80 443; do
    iptables -C INPUT -p tcp --dport $port -m state --state NEW -j ACCEPT 2>/dev/null \
      || iptables -I INPUT 5 -p tcp --dport $port -m state --state NEW -j ACCEPT
  done
  command -v netfilter-persistent >/dev/null && netfilter-persistent save >/dev/null 2>&1 || true
fi
log "systemd units"
install -m 644 "$APP"/deploy/systemd/*.service "$APP"/deploy/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now suite-web >/dev/null
systemctl restart suite-web
systemctl enable --now suite-worker@default >/dev/null
systemctl restart suite-worker@default
systemctl enable --now suite-health-check.timer suite-daily-summary.timer suite-lists-refresh.timer suite-tranco-refresh.timer suite-moneyfinder-check.timer suite-company-sync.timer suite-icij-load.timer suite-sanctions-load.timer suite-diavgeia-sync.timer suite-ted-sync.timer suite-m4-recheck.timer suite-docs-xray.timer suite-integrity-run.timer suite-power-sync.timer suite-social-sync.timer suite-social-discover.timer suite-gr-declarations.timer suite-place-sync.timer suite-sat-plots.timer suite-sat-run.timer >/dev/null

# ---------- Caddy ----------
DOMAIN=$(getenv DOMAIN); DOMAIN=${DOMAIN:-localhost}
if [ "$DOMAIN" != "localhost" ]; then
  log "caddy site for $DOMAIN"
  CF=/etc/caddy/Caddyfile
  install -d /etc/caddy/sites
  cp -a "$CF" "$CF.suite-bak" 2>/dev/null || true
  [ -f /etc/caddy/sites/suite.caddy ] && cp -a /etc/caddy/sites/suite.caddy /etc/caddy/sites/suite.caddy.bak
  sed -e "s/{\$SUITE_DOMAIN}/$DOMAIN/" -e "s/{\$SUITE_PORT}/$PORT/" "$APP/deploy/caddy/suite.caddy.tmpl" > /etc/caddy/sites/suite.caddy
  grep -q '^import sites/\*\.caddy' "$CF" || printf '\nimport sites/*.caddy\n' >> "$CF"
  if caddy validate --config "$CF" --adapter caddyfile >/dev/null 2>&1; then
    systemctl reload caddy
  else
    log "Caddy config invalid; rolling back"
    [ -f "$CF.suite-bak" ] && cp -a "$CF.suite-bak" "$CF"
    if [ -f /etc/caddy/sites/suite.caddy.bak ]; then mv /etc/caddy/sites/suite.caddy.bak /etc/caddy/sites/suite.caddy; else rm -f /etc/caddy/sites/suite.caddy; fi
    die "Caddy validation failed; nothing changed. Check DOMAIN in $ENVF"
  fi
else
  log "DOMAIN not set yet: skipping Caddy (set DOMAIN in $ENVF and run again)"
fi

# ---------- health ----------
sleep 2
if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null; then
  log "health OK on 127.0.0.1:$PORT"
else
  journalctl -u suite-web -n 30 --no-pager || true
  die "health check failed"
fi
cat <<EOF

Done.
  Health:        curl http://127.0.0.1:$PORT/health   (and https://$DOMAIN/health once DOMAIN is set)
  Add reviewer:  cd $APP && sudo -u suite SUITE_ENV=$ENVF $BASE/venv/bin/python -m cli reviewer-add <name>
  Test alert:    add TELEGRAM_BOT_TOKEN + TELEGRAM_ADMIN_CHAT_ID to $ENVF, then
                 cd $APP && sudo -u suite SUITE_ENV=$ENVF $BASE/venv/bin/python -m cli alert-test
EOF

#!/usr/bin/env bash
# Phase 8 (OSINT toolkit, front door, public site): run from Oracle Cloud Shell on the server after install-base.sh.
# The front door (search, graph, public cases, methods, corrections, lead queue) is served by the main app at https://$DOMAIN/.
set -euo pipefail
APP=/opt/suite/app; VENV=/opt/suite/venv
run() { sudo -u suite bash -c "cd $APP && SUITE_ENV=/opt/suite/.env $VENV/bin/python -m cli $*"; }
sudo -u suite "$VENV/bin/pip" install -q -r "$APP/requirements.txt"
sudo -u suite bash -c "cd $APP && SUITE_ENV=/opt/suite/.env $VENV/bin/alembic upgrade head"
run media-sync
run infra-crawl --media --source media-outlets
run gazette-sync
run crypto-sync
for t in infra media gazette crypto; do
  sudo cp "$APP/deploy/systemd/suite-$t.service" "$APP/deploy/systemd/suite-$t.timer" /etc/systemd/system/
done
sudo systemctl daemon-reload
for t in infra media gazette crypto; do sudo systemctl enable --now "suite-$t.timer"; done
echo "Front door: https://\$DOMAIN/   ·   journalists: python -m cli reviewer-add NAME --role journalist (prints a code once)"

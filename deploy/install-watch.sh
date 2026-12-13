#!/usr/bin/env bash
# Phase 6 (Watch): run from Oracle Cloud Shell on the server after install-base.sh.
# Installs the ONNX runtime, the YOLOX-nano detector (Apache-2.0) for E5, the orbit library, and enables the timers.
set -euo pipefail
APP=/opt/suite/app; VENV=/opt/suite/venv; DATA=/opt/suite/data
sudo -u suite "$VENV/bin/pip" install -q onnxruntime sgp4 websockets gtfs-realtime-bindings
sudo -u suite mkdir -p "$DATA/models"
if [ ! -s "$DATA/models/yolox_nano.onnx" ]; then
  sudo -u suite curl -fsSL -o "$DATA/models/yolox_nano.onnx" \
    https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx
fi
sudo -u suite bash -c "cd $APP && SUITE_ENV=/opt/suite/.env $VENV/bin/python -m cli cams-sync --rounds 40"
sudo -u suite bash -c "cd $APP && SUITE_ENV=/opt/suite/.env $VENV/bin/python -m cli vision-run --pick 200"
for t in cams-sync watch-sync watch-narrative vision-run; do
  sudo cp "$APP/deploy/systemd/suite-$t.service" "$APP/deploy/systemd/suite-$t.timer" /etc/systemd/system/
done
sudo systemctl daemon-reload
sudo systemctl enable --now suite-cams-sync.timer suite-watch-sync.timer suite-watch-narrative.timer suite-vision-run.timer
echo "Watch installed: open https://\$DOMAIN/tools/cams"

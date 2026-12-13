#!/usr/bin/env bash
# Phase 7 (watchdog modules): run from Oracle Cloud Shell on the server after install-base.sh.
# Installs the Python extras, the face detector used to blur Citizen Check photos (YuNet, MIT), the reference data,
# loads the first data sets and enables the timers. Optional keys go in /opt/suite/.env (edit it yourself).
set -euo pipefail
APP=/opt/suite/app; VENV=/opt/suite/venv; DATA=/opt/suite/data
run() { sudo -u suite bash -c "cd $APP && SUITE_ENV=/opt/suite/.env $VENV/bin/python -m cli $*"; }
sudo -u suite "$VENV/bin/pip" install -q shap openpyxl scikit-learn rapidfuzz pypdf opencv-python-headless onnxruntime
sudo apt-get install -y -q tesseract-ocr tesseract-ocr-ell poppler-utils >/dev/null
sudo -u suite mkdir -p "$DATA/models" "$DATA/property" "$DATA/fairprice" "$DATA/elections" "$DATA/citizen" "$DATA/ext"
[ -s "$DATA/models/face_yunet.onnx" ] || sudo -u suite curl -fsSL -o "$DATA/models/face_yunet.onnx" \
  https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
# reference data (public)
[ -s "$DATA/ext/sbti_companies.xlsx" ] || sudo -u suite curl -fsSL -o "$DATA/ext/sbti_companies.xlsx" https://files.sciencebasedtargets.org/production/files/companies-excel.xlsx
[ -s "$DATA/ext/banks_cbcr.xlsx" ] || sudo -u suite curl -fsSL -o "$DATA/ext/banks_cbcr.xlsx" https://taxobservatory.world/www-site/uploads/2022/02/Data_cbcr_bank-2.xlsx
run fairprice-sync --years 2023-2026
run mirrorgap-sync
run promises-sync --since 2019-01-01
run profitshift-load --euto "$DATA/ext/banks_cbcr.xlsx"
run plumes-sync --sbti "$DATA/ext/sbti_companies.xlsx"
run doubledip-sync --countries MD
run risk-run
run citizen-tasks
for t in fairprice promises mirrorgap plumes doubledip risk citizen copypaste; do
  sudo cp "$APP/deploy/systemd/suite-$t.service" "$APP/deploy/systemd/suite-$t.timer" /etc/systemd/system/
done
sudo systemctl daemon-reload
for t in fairprice promises mirrorgap plumes doubledip risk citizen copypaste; do sudo systemctl enable --now "suite-$t.timer"; done
echo "Watchdog installed: https://\$DOMAIN/tools/watchdog"
echo "Elections: load official polling-station CSVs with 'python -m cli elections-load' then 'elections-run' (see docs/modules/watchdog.md)."
echo "Offshore Property: download the HM Land Registry overseas-companies file into $DATA/property/ then run 'python -m cli property-sync'."

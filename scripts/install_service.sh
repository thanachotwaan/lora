#!/bin/bash
set -e

SERVICE_NAME=lora-backend

# คัดลอกไฟล์ systemd ไปที่ /etc/systemd/system/
sudo cp systemd/$SERVICE_NAME.service /etc/systemd/system/

# reload daemon
sudo systemctl daemon-reload

# enable และ start service
sudo systemctl enable $SERVICE_NAME
sudo systemctl start $SERVICE_NAME

echo "✅ Service $SERVICE_NAME ติดตั้งและเริ่มทำงานแล้ว"

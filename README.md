# Lora Backend

โปรเจกต์นี้คือ **LoRa TCP Backend** สำหรับเชื่อมต่อ Gateway → ส่งคำสั่ง `on/off/dim`

## วิธีใช้งาน (Dev)
```bash
# สร้าง venv
python -m venv .venv
source .venv/bin/activate   # Linux / Mac
.venv\Scripts\activate      # Windows

# ติดตั้ง dependency
pip install -r requirements.txt

# รัน
python lora_backend.py

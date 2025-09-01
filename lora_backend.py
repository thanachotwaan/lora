# lora_backend.py
# Four-Faith TCP <-> LoRaWAN (embedded NS, TCP interface)
# คำสั่ง: on | off | dim <0-100> | exit

import socket, struct, json, os, base64, threading, time

HOST = "0.0.0.0"
PORT = 5000

# ==== ตั้งค่าของคุณ ====
DEV_EUI = "2c6b6f2c00001613"   # devEui ของหลอด
FPORT   = 223                  # ใช้พอร์ตที่ทดสอบแล้วผ่านหน้าเว็บ
DEVICE_ADDR_HEX = "00000001"  # address 4 ไบต์ของโคม (ตามโปรโตคอล SHUNCOM)

# ==== CRC16/MODBUS (LE) ====
def crc16_modbus_le(data: bytes) -> bytes:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return struct.pack("<H", crc & 0xFFFF)  # little-endian (low byte first)

# ==== สร้าง payload SHUNCOM ====
# 0x15 0x0A + [ADDR4] + [PORT] + [ACTION] + CRC16_LE
def shuncom_on() -> bytes:
    # port=0x05, action=0x00
    prefix = bytes.fromhex("150A" + DEVICE_ADDR_HEX + "05" + "00")
    return prefix + crc16_modbus_le(prefix)

def shuncom_off() -> bytes:
    # port=0x05, action=0x01
    prefix = bytes.fromhex("150A" + DEVICE_ADDR_HEX + "05" + "01")
    return prefix + crc16_modbus_le(prefix)

def shuncom_dim(percent: int) -> bytes:
    if not (0 <= percent <= 100):
        raise ValueError("percent must be 0..100")
    # port=0x04, action=0x00..0x64 (0..100%)
    val_hex = f"{percent:02X}"
    prefix = bytes.fromhex("150A" + DEVICE_ADDR_HEX + "04" + val_hex)
    return prefix + crc16_modbus_le(prefix)

# ==== สร้างเฟรม TCP (Four-Faith Embedded NS TCP) ====
# FE 01 + [len:2 BE] + [type:1] + [rand:2] + JSON
def build_tcp_frame(frame_type: int, json_obj: dict) -> bytes:
    body = json.dumps(json_obj, separators=(",", ":")).encode()
    header = b"\xFE\x01" + struct.pack(">H", len(body)) + bytes([frame_type]) + os.urandom(2)
    return header + body

def make_downlink(dev_eui: str, raw_data: bytes, confirmed=True, fport=FPORT) -> bytes:
    return build_tcp_frame(0x02, {
        "devEui": dev_eui,
        "confirmed": bool(confirmed),
        "fPort": int(fport),
        "data": base64.b64encode(raw_data).decode()
    })

# ==== การเชื่อมต่อเกตเวย์ TCP ====
gw_conn = None
gw_lock = threading.Lock()

def handle_gateway(conn: socket.socket, addr):
    global gw_conn
    print(f"[GW connected] {addr}")
    with gw_lock:
        gw_conn = conn
    try:
        # อ่าน log uplink/ack จากเกตเวย์ ไว้ดูสถานะ
        while True:
            hdr = conn.recv(2)
            if not hdr:
                break
            if hdr != b"\xFE\x01":
                # ไม่ใช่เฟรมโปรโตคอลนี้ ข้าม
                continue
            lb = conn.recv(2)
            if len(lb) < 2:
                break
            json_len = struct.unpack(">H", lb)[0]
            typ = conn.recv(1)      # 1 byte
            _rnd = conn.recv(2)     # 2 bytes
            body = b""
            while len(body) < json_len:
                chunk = conn.recv(json_len - len(body))
                if not chunk:
                    break
                body += chunk
            try:
                js = json.loads(body.decode())
            except Exception:
                js = {"raw_hex": body.hex()}
            print(f"[RX type={typ.hex()}] {js}")
    finally:
        print(f"[GW disconnected] {addr}")
        with gw_lock:
            if gw_conn is conn:
                gw_conn = None
        conn.close()

def send_raw(raw: bytes, note: str):
    frame = make_downlink(DEV_EUI, raw, confirmed=True, fport=FPORT)
    with gw_lock:
        if not gw_conn:
            print("ยังไม่มีการเชื่อมต่อจากเกตเวย์")
            return False
        gw_conn.sendall(frame)
    print(f"[TX] {note} fPort={FPORT} data_b64={base64.b64encode(raw).decode()}")
    return True

# ==== คำสั่งระดับสูง (3 คำสั่งเท่านั้น) ====
DELAY_S = 0.5  # หน่วงสั้นๆ ระหว่างคำสั่งที่ต้องส่งต่อเนื่อง

def cmd_on():
    """
    แก้เคสดิมติดค้าง: สั่งเปิดรีเลย์ แล้วตามด้วยดิม 100%
    """
    ok = send_raw(shuncom_on(), "ON(realy)")
    if ok:
        time.sleep(DELAY_S)
        send_raw(shuncom_dim(100), "DIM 100% (force full after ON)")

def cmd_off():
    send_raw(shuncom_off(), "OFF")

def cmd_dim(pct: int):
    """
    กติกา:
    - ถ้า pct == 0 : ถือเป็นดับไฟ -> ส่ง OFF
    - ถ้า pct > 0 : เปิดรีเลย์ แล้วตามด้วย DIM=pct
      (เพื่อให้จากสถานะ off หรือ on ที่ดิมต่ำๆ ไปยังค่าที่ต้องการได้แน่นอน)
    """
    pct = max(0, min(100, int(pct)))
    if pct == 0:
        send_raw(shuncom_off(), "OFF (by dim 0)")
        return
    ok = send_raw(shuncom_on(), "ON(before dim)")
    if ok:
        time.sleep(DELAY_S)
        send_raw(shuncom_dim(pct), f"DIM {pct}%")

def input_loop():
    print("พิมพ์คำสั่ง: on | off | dim <0-100> | exit")
    while True:
        try:
            line = input("cmd> ").strip()
        except EOFError:
            break
        if not line:
            continue
        if line.lower() in ("exit", "quit"):
            break
        parts = line.split()
        try:
            if parts[0] == "on":
                cmd_on()
            elif parts[0] == "off":
                cmd_off()
            elif parts[0] == "dim" and len(parts) == 2:
                cmd_dim(int(parts[1]))
            else:
                print("ใช้ได้: on | off | dim <0-100> | exit")
        except Exception as e:
            print(f"error: {e}")

def main():
    threading.Thread(target=input_loop, daemon=True).start()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((HOST, PORT))
        s.listen(2)
        print(f"[TCP] listening on {HOST}:{PORT}")
        while True:
            conn, addr = s.accept()
            threading.Thread(target=handle_gateway, args=(conn, addr), daemon=True).start()

if __name__ == "__main__":
    main()

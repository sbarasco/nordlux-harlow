"""Envoie UNE commande de test nommée à la lampe. usage: probe.py <nom>"""
import asyncio, sys
from mesh import Mesh

def rgb(r, g, b, bri=100, uv=0, t=0, room=0):
    return bytes([0xD2, 0x11, 0x11, r, g, b, uv & 0xFF, (uv >> 8) & 0xFF, t, room, bri])

def steps(tid):
    L = lambda x: x.to_bytes(2, "little")
    return {
      "ref":   rgb(255, 255, 255, bri=100),
      "A":     b"\x82\x5f" + L(65535) + L(2200) + bytes(2) + bytes([tid, 1, 1]),   # CTL 2200K 100%
      "B":     b"\x82\x5f" + L(65535) + L(6500) + bytes(2) + bytes([tid, 1, 1]),   # CTL 6500K 100%
      "C":     b"\x82\x4d" + L(9830) + bytes([tid, 1, 1]),                         # Lightness 15%
      "D":     bytes([0x82, 0x03, 0, tid, 1, 1]),                                  # OnOff OFF
      "E":     bytes([0x82, 0x03, 1, tid, 1, 1]),                                  # OnOff ON
      "F":     rgb(255, 255, 255, bri=15),
      "G":     rgb(255, 255, 255, bri=0),
      "H":     rgb(0, 0, 0, bri=100),
      # protocole réel de l'appli : CTL Set Unack (0x825F), luminosité en % brut, température en K brut
      "OFF2":  b"\x82\x5f" + L(0) + L(15000) + bytes(2) + bytes([tid, 0, 1]),
      "ON2":   b"\x82\x5f" + L(0) + L(10000) + bytes(2) + bytes([tid, 0, 1]),
      "W2200": b"\x82\x5f" + L(100) + L(2200) + bytes(2) + bytes([tid, 4, 1]),
      "W6500": b"\x82\x5f" + L(100) + L(6500) + bytes(2) + bytes([tid, 4, 1]),
      "C2200": b"\x82\x5f" + L(101) + L(2200) + bytes(2) + bytes([tid, 4, 1]),   # température seule (bri=101 = inchangée)
      "C6500": b"\x82\x5f" + L(101) + L(6500) + bytes(2) + bytes([tid, 4, 1]),
      "C4000": b"\x82\x5f" + L(101) + L(4000) + bytes(2) + bytes([tid, 4, 1]),
      "B100":  b"\x82\x5f" + L(100) + L(901) + bytes(2) + bytes([tid, 4, 1]),    # luminosité seule (cct=901 = inchangée)
      "B20":   b"\x82\x5f" + L(20) + L(901) + bytes(2) + bytes([tid, 4, 1]),
      # DoubleRing : opcode 0xC5 ; payload [bri, temp_lo, temp_hi, uv_lo, uv_hi, time, room, flag]
      "D1_2200": bytes([0xC5,0x11,0x11, 101, 2200 & 255, 2200 >> 8, 0, 0, 4, 0, 1]),
      "D1_6500": bytes([0xC5,0x11,0x11, 101, 6500 & 255, 6500 >> 8, 0, 0, 4, 0, 1]),
      "D2_2200": bytes([0xC5,0x11,0x11, 101, 2200 & 255, 2200 >> 8, 0, 0, 4, 0, 2]),
      "D2_6500": bytes([0xC5,0x11,0x11, 101, 6500 & 255, 6500 >> 8, 0, 0, 4, 0, 2]),
      "K802": b"\x82\x5f" + L(101) + L(802) + bytes(2) + bytes([tid, 4, 1]),
      "K850": b"\x82\x5f" + L(101) + L(850) + bytes(2) + bytes([tid, 4, 1]),
      "K900": b"\x82\x5f" + L(101) + L(900) + bytes(2) + bytes([tid, 4, 1]),
      "K800": b"\x82\x5f" + L(101) + L(800) + bytes(2) + bytes([tid, 4, 1]),
      "K880": b"\x82\x5f" + L(101) + L(880) + bytes(2) + bytes([tid, 4, 1]),
      **{f"T{v}": b"\x82\x5f" + L(101) + L(v) + bytes(2) + bytes([tid, 4, 1]) for v in (875,810,820,830,840,860,870,890,910,920,930,940,950,975,1000,1100,1200,1500,2000,3000)},
      "W20":   b"\x82\x5f" + L(20) + L(4000) + bytes(2) + bytes([tid, 4, 1]),
    }

async def main(name):
    async with Mesh() as m:
        tid = m.next_seq() & 0xFF
        acc = steps(tid)[name]
        await m.send_access(m.st["unicast"], acc)
        await asyncio.sleep(1.5)
    print("envoyé:", name)

asyncio.run(main(sys.argv[1]))

#!/usr/bin/env python3
"""Contrôle de la Nordlux Harlow (Bluetooth Mesh) depuis le PC.

  harlow.py                        (sans argument) ouvre la fenêtre graphique
  harlow.py -h | --help            cette aide
  harlow.py on | off
  harlow.py level <1-100>          luminosité du blanc
  harlow.py temp <0-100>           0 = blanc très chaud, 100 = blanc froid
  harlow.py white [lum] [temp]     repasse en mode blanc (défaut 100 / 50)
  harlow.py status                 état : allumée ?, mode, luminosité/température du blanc
  harlow.py gui                    fenêtre graphique
  harlow.py setup                  ajoute la lampe au réseau (après réinitialisation)
  harlow.py rgb <r> <g> <b> [lum]  couleur (0-255), lum 0-100 (défaut 100)
Prérequis : harlow.py setup (une fois, après réinitialisation de la lampe).
"""
import asyncio, sys
from mesh import Mesh

T_MIN, T_MAX = 800, 900          # échelle de température de la lampe
HOLD_BRI, HOLD_T = 101, 901      # « ne pas changer »

def L(x): return int(x).to_bytes(2, "little")
def ctl(bri, t, tid, trans=4): return b"\x82\x5f" + L(bri) + L(t) + bytes(2) + bytes([tid, trans, 1])
def rgb(r, g, b, bri=100): return bytes([0xD2, 0x11, 0x11, r, g, b, 0, 0, 4, 0, bri])
def clamp(v, lo, hi): return max(lo, min(hi, int(v)))

async def run(args):
    cmd = args[0] if args else ""
    async with Mesh() as m:
        a = m.st["unicast"]
        send = lambda p: m.send_access(a, p)
        tid = lambda: m.next_seq() & 0xFF
        if cmd == "off":    await send(ctl(0, 15000, tid(), 0))
        elif cmd == "on":   await send(ctl(0, 10000, tid(), 0))
        elif cmd == "level": await send(ctl(clamp(args[1], 1, 100), HOLD_T, tid()))
        elif cmd == "temp":  await send(ctl(HOLD_BRI, T_MIN + clamp(args[1], 0, 100) * (T_MAX - T_MIN) // 100, tid()))
        elif cmd == "white":
            bri = clamp(args[1], 1, 100) if len(args) > 1 else 100
            t = T_MIN + clamp(args[2], 0, 100) * (T_MAX - T_MIN) // 100 if len(args) > 2 else (T_MIN + T_MAX) // 2
            await send(ctl(0, 15000, tid(), 0)); await asyncio.sleep(2)   # sortie du mode RVB
            await send(ctl(0, 10000, tid(), 0)); await asyncio.sleep(2)
            await send(ctl(bri, t, tid()))
        elif cmd == "rgb":
            r, g, b = (clamp(x, 0, 255) for x in args[1:4])
            await send(rgb(r, g, b, clamp(args[4], 0, 100) if len(args) > 4 else 100))
        elif cmd == "status":
            ctl_s = await m.request(a, b"\x82\x5d", b"\x82\x60", timeout=5)
            onoff = await m.request(a, b"\x82\x01", b"\x82\x04", timeout=5)
            lum, t = int.from_bytes(ctl_s[2:4], "little"), int.from_bytes(ctl_s[4:6], "little")
            pct = clamp((t - T_MIN) * 100 / (T_MAX - T_MIN), 0, 100)
            print(f"allumée : {'oui' if onoff[2] else 'non'}")
            if t > T_MAX:   # la lampe rapporte 901 quand elle est en mode RVB
                print("mode : RVB (couleur et luminosité RVB non relues)")
            else:
                print(f"mode : blanc, luminosité {lum} %, température {pct:.0f}/100 (0=chaud, 100=froid)")
        else:
            print(__doc__); return 1
        await asyncio.sleep(1)

def main():
    a = sys.argv[1:]
    if a[:1] in (["-h"], ["--help"], ["help"]):
        print(__doc__)
    elif not a or a[:1] == ["gui"]:     # sans argument : interface graphique (imports différés, Qt chargé à la demande)
        import gui; gui.main()
    elif a[:1] == ["setup"]:
        import setup_lamp; setup_lamp.run()
    else:
        sys.exit(asyncio.run(run(a)) or 0)

if __name__ == "__main__":
    main()

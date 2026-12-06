"""Configure la lampe : composition, AppKey, binding des modèles."""
import asyncio, struct
from mesh import Mesh

def parse_comp(d):
    cid, pid, vid, crpl, feat = struct.unpack("<5H", d[:10]); p = 10; els = []
    while p < len(d):
        loc, ns, nv = struct.unpack("<HBB", d[p:p+4]); p += 4
        sig = [struct.unpack("<H", d[p+2*i:p+2*i+2])[0] for i in range(ns)]; p += 2*ns
        ven = []
        for i in range(nv):
            c, m = struct.unpack("<HH", d[p:p+4]); ven.append((c, m)); p += 4
        els.append((sig, ven))
    return (cid, pid, vid, crpl, feat), els

async def configure(m):
    if True:
        a = m.st["unicast"]
        r = await m.request(a, b"\x80\x08\x00", b"\x02", app=False)
        print("composition:", r.hex())
        info, els = parse_comp(r[2:])
        print("company/product/version/crpl/features:", [hex(x) for x in info])
        for i, (sig, ven) in enumerate(els):
            print(f" élément {i} (adresse {a+i:#06x}): SIG", [hex(x) for x in sig], "vendor", [(hex(c), hex(x)) for c, x in ven])
        idx = bytes([0x00, 0x00, 0x00])  # netidx 0, appidx 0
        r = await m.request(a, b"\x00" + idx + m.appkey, b"\x80\x03", app=False)
        print("AppKey add status:", r.hex(), "(00 = succès)" )
        for i, (sig, ven) in enumerate(els):
            for mid in sig:
                if mid in (0x1000, 0x1001, 0x1300, 0x1302, 0x1303, 0x1305, 0x1306, 0x1307, 0x1308, 0x1309, 0x130b, 0x130c, 0x1203, 0x1204):
                    r = await m.request(a, b"\x80\x3d" + struct.pack("<HHH", a+i, 0, mid), b"\x80\x3e", app=False)
                    print(f"bind élément {i} modèle {mid:#06x}: statut {r[2]}")
        for i, (sig, ven) in enumerate(els):
            for comp, mid in ven:
                r = await m.request(a, b"\x80\x3d" + struct.pack("<HHHH", a+i, 0, comp, mid), b"\x80\x3e", app=False)
                print(f"bind VENDEUR élément {i} entreprise {comp:#06x} modèle {mid:#06x}: statut {r[2]}")
        r = await m.request(a, b"\x80\x13\x01", b"\x80\x14", app=False)
        print("GATT proxy set:", r.hex())
        m.st["configured"] = True


async def main():
    async with Mesh() as m:
        await configure(m)

if __name__ == "__main__":
    asyncio.run(main())

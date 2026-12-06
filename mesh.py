"""Couche réseau/transport/accès Bluetooth Mesh via un nœud Proxy GATT."""
import asyncio, json, os, struct
from bleak import BleakClient, BleakScanner
from meshcrypto import *
from provision import ProxyLink, STATE

PROXY_SVC = "00001828-0000-1000-8000-00805f9b34fb"
PROXY_IN = "00002add-0000-1000-8000-00805f9b34fb"
PROXY_OUT = "00002ade-0000-1000-8000-00805f9b34fb"


def load_state():
    return json.load(open(STATE))


class Mesh:
    def __init__(self):
        self.st = load_state()
        self.netkey = bytes.fromhex(self.st["netkey"])
        self.appkey = bytes.fromhex(self.st["appkey"])
        self.devkey = bytes.fromhex(self.st["devkey"])
        self.iv = self.st["ivindex"].to_bytes(4, "big")
        self.nid, self.enc, self.priv = k2(self.netkey, b"\x00")
        self.net_id = k3(self.netkey)
        self.aid = k4(self.appkey)
        self.src = self.st["our_addr"]
        self.access_q = asyncio.Queue()
        self.segs = {}
        self.acks = {}
        self.ack_tasks = {}
        self.done = set()
        self.ack_ev = asyncio.Event()

    # --- état ---
    def next_seq(self):
        s = self.st["seq"]; self.st["seq"] = s + 1
        return s

    def save(self):
        json.dump(self.st, open(STATE, "w"), indent=2)

    # --- connexion ---
    async def find_proxy(self, timeout=10):
        found = {}
        def cb(d, adv):
            sd = adv.service_data.get(PROXY_SVC)
            if sd and ((sd[0] == 0 and sd[1:9] == self.net_id) or d.address == self.st.get("address")):
                found[d.address] = (adv.rssi, d)
        async with BleakScanner(cb):
            for _ in range(int(timeout * 4)):
                if found: break
                await asyncio.sleep(0.25)
        if not found:
            raise RuntimeError("lampe (proxy mesh) introuvable")
        return max(found.values(), key=lambda x: x[0])[1]

    async def __aenter__(self):
        addr = await self.find_proxy()
        self.client = BleakClient(addr, timeout=30)  # addr = BLEDevice
        await self.client.connect()
        self.link = ProxyLink(self.client, PROXY_IN, PROXY_OUT, 0)
        await self.link.start()
        self._rx = asyncio.create_task(self._rx_loop())
        # filtre proxy en liste noire vide => on reçoit tout
        await self._send_network(ctl=True, ttl=0, dst=0, transport=b"\x00\x01", proxy_cfg=True)
        await asyncio.sleep(0.5)
        return self

    async def __aexit__(self, *a):
        self._rx.cancel()
        self.save()
        await self.client.disconnect()

    # --- réseau ---
    async def _send_network(self, ctl, ttl, dst, transport, proxy_cfg=False):
        seq = self.next_seq()
        miclen = 8 if ctl else 4
        ctl_ttl = (0x80 if ctl else 0) | ttl
        seqb = seq.to_bytes(3, "big")
        ntype = b"\x03" if proxy_cfg else b"\x00"
        nonce = ntype + bytes([ctl_ttl]) + seqb + self.src.to_bytes(2, "big") + b"\x00\x00" + self.iv
        enc = ccm_encrypt(self.enc, nonce, dst.to_bytes(2, "big") + transport, miclen)
        pecb = aes_ecb(self.priv, bytes(5) + self.iv + enc[:7])[:6]
        obf = bytes(a ^ b for a, b in zip(bytes([ctl_ttl]) + seqb + self.src.to_bytes(2, "big"), pecb))
        pdu = bytes([self.iv[3] & 1 << 7 | self.nid]) + obf + enc
        if os.environ.get("MESHDEBUG"): print(f"  tx seq={seq} dst={dst:#06x} ctl={ctl} transport={transport.hex()}")
        await self.link.send(pdu, ptype=2 if proxy_cfg else 0)
        return seq

    async def _send_network_seq(self, seq, *a, **k):
        assert self.st['seq'] == seq
        return await self._send_network(*a, **k)

    async def _rx_loop(self):
        while True:
            t, pdu = await self.link.recv(timeout=3600)
            if t != 0:
                continue
            try:
                await self._on_network(pdu)
            except Exception as e:
                print("rx err", e)

    async def _on_network(self, pdu):
        if pdu[0] & 0x7F != self.nid:
            return
        pecb = aes_ecb(self.priv, bytes(5) + self.iv + pdu[7:14])[:6]
        dec = bytes(a ^ b for a, b in zip(pdu[1:7], pecb))
        ctl, ttl = dec[0] >> 7, dec[0] & 0x7F
        seq = int.from_bytes(dec[1:4], "big"); src = int.from_bytes(dec[4:6], "big")
        miclen = 8 if ctl else 4
        nonce = b"\x00" + dec[:1] + dec[1:4] + dec[4:6] + b"\x00\x00" + self.iv
        pl = ccm_decrypt(self.enc, nonce, pdu[7:], miclen)
        dst = int.from_bytes(pl[:2], "big"); tr = pl[2:]
        if os.environ.get("MESHDEBUG"): print(f"  rx seq={seq} src={src:#06x} dst={dst:#06x} ctl={ctl} transport={tr.hex()}")
        if dst != self.src:
            return
        if ctl:
            if os.environ.get("MESHDEBUG"): print("  ctl rx", src, tr.hex())
            if tr[0] & 0x7F == 0 and len(tr) >= 7:
                sz = (int.from_bytes(tr[1:3], "big") >> 2) & 0x1FFF
                self.acks[(src, sz)] = int.from_bytes(tr[3:7], "big")
                self.ack_ev.set()
            return
        await self._on_lower_access(src, seq, tr)

    # --- transport ---
    async def _on_lower_access(self, src, seq, tr):
        akf, aid = (tr[0] >> 6) & 1, tr[0] & 0x3F
        if not tr[0] & 0x80:
            self._deliver(src, seq, akf, 0, tr[1:], seq)
            return
        v = int.from_bytes(tr[1:4], "big")
        szmic, seqzero, so, sn = v >> 23, (v >> 10) & 0x1FFF, (v >> 5) & 0x1F, v & 0x1F
        seqauth = seq - ((seq - seqzero) & 0x1FFF)
        key = (src, seqzero)
        if key in self.done:  # retransmission d'un message déjà complet : réacquitter
            await self._ack(src, seqzero, (1 << (sn + 1)) - 1)
            return
        s = self.segs.setdefault(key, {})
        s[so] = tr[4:]
        t = self.ack_tasks.pop(key, None)
        if t: t.cancel()
        if len(s) == sn + 1:
            full = b"".join(s[i] for i in range(sn + 1)); del self.segs[key]
            self.done.add(key)
            self._deliver(src, seqauth, akf, szmic, full, seqauth)
            await self._ack(src, seqzero, (1 << (sn + 1)) - 1)
        else:
            self.ack_tasks[key] = asyncio.create_task(self._late_ack(key, src, seqzero))

    async def _late_ack(self, key, src, seqzero):
        await asyncio.sleep(0.4)
        s = self.segs.get(key, {})
        await self._ack(src, seqzero, sum(1 << i for i in s))

    async def _ack(self, src, seqzero, bits):
        ackpdu = b"\x00" + ((seqzero << 2) & 0xFFFF).to_bytes(2, "big") + bits.to_bytes(4, "big")
        await self._send_network(True, 5, src, ackpdu)

    def _deliver(self, src, seq, akf, szmic, upper, seqauth):
        miclen = 8 if szmic else 4
        key = self.appkey if akf else self.devkey
        nonce = bytes([1 if akf else 2, szmic << 7]) + seqauth.to_bytes(3, "big") + src.to_bytes(2, "big") \
            + self.src.to_bytes(2, "big") + self.iv
        try:
            acc = ccm_decrypt(key, nonce, upper, miclen)
        except Exception:
            print("déchiffrement accès échoué", upper.hex()); return
        self.access_q.put_nowait((src, acc))

    async def send_access(self, dst, access: bytes, app=True, force_seg=False):
        key = self.appkey if app else self.devkey
        seq0 = self.st["seq"]
        nonce = bytes([1 if app else 2, 0]) + seq0.to_bytes(3, "big") + self.src.to_bytes(2, "big") \
            + dst.to_bytes(2, "big") + self.iv
        upper = ccm_encrypt(key, nonce, access, 4)
        hdr = (0x40 | self.aid) if app else 0
        if len(upper) <= 15 and not force_seg:
            await self._send_network(False, 5, dst, bytes([hdr]) + upper)
            return
        chunks = [upper[i:i + 12] for i in range(0, len(upper), 12)]
        sn = len(chunks) - 1
        seqzero = seq0 & 0x1FFF
        full = (1 << len(chunks)) - 1
        self.acks.pop((dst, seqzero), None)
        for attempt in range(5):
            have = self.acks.get((dst, seqzero), 0)
            if have == full:
                return
            for i, ch in enumerate(chunks):
                if have >> i & 1:
                    continue
                v = (0 << 23) | (seqzero << 10) | (i << 5) | sn
                pdu = bytes([0x80 | hdr]) + v.to_bytes(3, "big") + ch
                if attempt == 0 and i == 0:
                    await self._send_network_seq(seq0, False, 5, dst, pdu)
                else:
                    await self._send_network(False, 5, dst, pdu)
                await asyncio.sleep(0.1)
            self.ack_ev.clear()
            try:
                await asyncio.wait_for(self.ack_ev.wait(), 2.5)
            except asyncio.TimeoutError:
                pass

    async def request(self, dst, access, expect_op: bytes, app=True, timeout=8):
        await self.send_access(dst, access, app)
        end = asyncio.get_event_loop().time() + timeout
        while True:
            left = end - asyncio.get_event_loop().time()
            if left <= 0:
                raise TimeoutError(f"pas de réponse {expect_op.hex()}")
            src, acc = await asyncio.wait_for(self.access_q.get(), left)
            if src == dst and acc.startswith(expect_op):
                return acc

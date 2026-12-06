"""Provisioning PB-GATT d'une lampe Bluetooth Mesh. Écrit state.json."""
import asyncio, json, os, shutil, sys
from bleak import BleakClient, BleakScanner
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from meshcrypto import *

PROV_SVC = "00001827-0000-1000-8000-00805f9b34fb"
DATA_IN = "00002adb-0000-1000-8000-00805f9b34fb"
DATA_OUT = "00002adc-0000-1000-8000-00805f9b34fb"
CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "harlow")
STATE = os.path.join(CONFIG_DIR, "state.json")        # contient les clés du réseau : secret
_LEGACY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")

def _prepare_config():
    os.makedirs(CONFIG_DIR, mode=0o700, exist_ok=True)
    if not os.path.exists(STATE) and os.path.exists(_LEGACY):   # ancien emplacement (dossier du projet)
        shutil.copy2(_LEGACY, STATE)
        print("état migré vers", STATE)
    if os.path.exists(STATE):
        os.chmod(STATE, 0o600)
_prepare_config()


class ProxyLink:
    """Transport Proxy PDU (SAR) au-dessus de deux caractéristiques GATT."""
    def __init__(self, client, char_in, char_out, ptype):
        self.c, self.cin, self.cout, self.ptype = client, char_in, char_out, ptype
        self.q = asyncio.Queue(); self.buf = b""; self.lock = asyncio.Lock()

    async def start(self):
        await self.c.start_notify(self.cout, self._on)

    def _on(self, _, data):
        data = bytes(data); sar, t = data[0] >> 6, data[0] & 0x3F
        if sar in (0, 1): self.buf = b""
        self.buf += data[1:]
        if sar in (0, 3):
            self.q.put_nowait((t, self.buf)); self.buf = b""

    async def send(self, pdu: bytes, ptype=None):
        ptype = self.ptype if ptype is None else ptype
        mx = 19  # MTU ATT par défaut (23) : 20 octets utiles moins l'octet SAR ; valeur sûre, sans négociation
        chunks = [pdu[i:i + mx] for i in range(0, len(pdu), mx)] or [b""]
        async with self.lock:  # jamais d'entrelacement de fragments entre deux PDU
            for i, ch in enumerate(chunks):
                sar = 0 if len(chunks) == 1 else (1 if i == 0 else (3 if i == len(chunks) - 1 else 2))
                await self.c.write_gatt_char(self.cin, bytes([sar << 6 | ptype]) + ch, response=False)
                await asyncio.sleep(0.03)
            await asyncio.sleep(0.08)

    async def recv(self, timeout=30):
        return await asyncio.wait_for(self.q.get(), timeout)


async def provision(dev, unicast=0x0010):
    address = dev if isinstance(dev, str) else dev.address
    print("connexion à", address)
    async with BleakClient(dev, timeout=30) as cl:
        link = ProxyLink(cl, DATA_IN, DATA_OUT, 3)
        await link.start()

        async def expect(op):
            _, p = await link.recv()
            if p[0] == 0x09:
                raise RuntimeError(f"Provisioning failed, code {p[1]}")
            if p[0] != op:
                raise RuntimeError(f"attendu {op:#x}, reçu {p.hex()}")
            return p[1:]

        invite = bytes([0x00, 0x00])
        await link.send(invite)
        caps = await expect(0x01)
        print("capabilities:", caps.hex(), "éléments:", caps[0],
              "algos:", int.from_bytes(caps[1:3], "big"), "oob pubkey:", caps[3],
              "static oob:", caps[4], "out oob size/action:", caps[5], caps[6:8].hex(),
              "in oob size/action:", caps[8], caps[9:11].hex())
        start = bytes([0x02, 0, 0, 0, 0, 0])  # FIPS P-256, pas d'OOB, auth none
        await link.send(start)

        priv = ec.generate_private_key(ec.SECP256R1())
        nums = priv.public_key().public_numbers()
        my_pub = nums.x.to_bytes(32, "big") + nums.y.to_bytes(32, "big")
        await link.send(b"\x03" + my_pub)
        dev_pub = await expect(0x03)
        dp = ec.EllipticCurvePublicNumbers(int.from_bytes(dev_pub[:32], "big"),
                                           int.from_bytes(dev_pub[32:], "big"), ec.SECP256R1()).public_key()
        secret = priv.exchange(ec.ECDH(), dp)

        conf_inputs = invite[1:] + caps + start[1:] + my_pub + dev_pub
        conf_salt = s1(conf_inputs)
        conf_key = k1(secret, conf_salt, b"prck")
        rand = os.urandom(16)
        await link.send(b"\x05" + cmac(conf_key, rand + bytes(16)))
        dev_conf = await expect(0x05)
        await link.send(b"\x06" + rand)
        dev_rand = await expect(0x06)
        if cmac(conf_key, dev_rand + bytes(16)) != dev_conf:
            raise RuntimeError("confirmation de la lampe invalide")

        prov_salt = s1(conf_salt + rand + dev_rand)
        session_key = k1(secret, prov_salt, b"prsk")
        nonce = k1(secret, prov_salt, b"prsn")[3:]
        dev_key = k1(secret, prov_salt, b"prdk")

        netkey = os.urandom(16)
        data = netkey + (0).to_bytes(2, "big") + b"\x00" + (0).to_bytes(4, "big") + unicast.to_bytes(2, "big")
        await link.send(b"\x07" + ccm_encrypt(session_key, nonce, data, 8))
        await expect(0x08)
        print("provisioning réussi")
        n = caps[0]
    state = dict(address=address, netkey=netkey.hex(), appkey=os.urandom(16).hex(), devkey=dev_key.hex(),
                 unicast=unicast, elements=n, ivindex=0, seq=1, our_addr=0x0001)
    json.dump(state, open(STATE, "w"), indent=2); os.chmod(STATE, 0o600)
    print("état sauvegardé dans", STATE)
    return state

async def main():
    dev = None
    for _ in range(3):
        devs = await BleakScanner.discover(timeout=8, return_adv=True)
        for a, (d, adv) in devs.items():
            if PROV_SVC in adv.service_uuids:
                dev = d; break
        if dev: break
    if not dev:
        sys.exit("aucune lampe en mode provisioning trouvée (reset nécessaire ?)")
    await provision(dev)

if __name__ == "__main__":
    asyncio.run(main())

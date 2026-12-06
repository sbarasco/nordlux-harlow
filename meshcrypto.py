"""Primitives cryptographiques Bluetooth Mesh (spec 1.0, section 3.8.2)."""
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.cmac import CMAC
from cryptography.hazmat.primitives.ciphers.aead import AESCCM


def cmac(key: bytes, msg: bytes) -> bytes:
    c = CMAC(algorithms.AES(key))
    c.update(msg)
    return c.finalize()


def aes_ecb(key: bytes, block: bytes) -> bytes:
    e = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return e.update(block) + e.finalize()


def ccm_encrypt(key, nonce, plaintext, mic_len, aad=b""):
    return AESCCM(key, tag_length=mic_len).encrypt(nonce, plaintext, aad or None)


def ccm_decrypt(key, nonce, data, mic_len, aad=b""):
    return AESCCM(key, tag_length=mic_len).decrypt(nonce, data, aad or None)


def s1(m: bytes) -> bytes:
    return cmac(bytes(16), m)


def k1(n: bytes, salt: bytes, p: bytes) -> bytes:
    return cmac(cmac(salt, n), p)


def k2(n: bytes, p: bytes):
    """Retourne (nid, encryption_key, privacy_key)."""
    t = cmac(s1(b"smk2"), n)
    t1 = cmac(t, p + b"\x01")
    t2 = cmac(t, t1 + p + b"\x02")
    t3 = cmac(t, t2 + p + b"\x03")
    k = (t1 + t2 + t3)[15:]  # 263 bits
    return k[0] & 0x7F, k[1:17], k[17:33]


def k3(n: bytes) -> bytes:
    return cmac(cmac(s1(b"smk3"), n), b"id64\x01")[8:]


def k4(n: bytes) -> int:
    return cmac(cmac(s1(b"smk4"), n), b"id6\x01")[15] & 0x3F

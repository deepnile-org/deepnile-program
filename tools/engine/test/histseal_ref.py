"""The history key's seal as the suite makes and opens it (docs/program-spec.md 94.2; round P84), beside the engine's
tools/engine/histseal.h. Python's `cryptography` gives X25519, Ed25519 and ChaCha20-Poly1305; HChaCha20 is written
here, so XChaCha20-Poly1305 is Monocypher's crypto_aead_lock (libsodium's xchacha20poly1305_ietf). Also: a device's
link key from its seed (mt-id.h's link_secret), a key file's seed as the engine wrote it, and field 13 and an OWNREC
(directory-spec 3b.1, mt-card.h) made by a test owner key.
"""
import hashlib
import struct
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

RAW = (Encoding.Raw, PublicFormat.Raw)


def _rotl(v, n):
    return ((v << n) & 0xffffffff) | (v >> (32 - n))


def hchacha20(key, nonce16):
    """RFC draft-irtf-cfrg-xchacha 2.2: the subkey from the key and the nonce's first 16 bytes"""
    s = list(struct.unpack("<4I", b"expand 32-byte k")) + list(struct.unpack("<8I", key)) + list(struct.unpack("<4I", nonce16))

    def qr(a, b, c, d):
        s[a] = (s[a] + s[b]) & 0xffffffff; s[d] = _rotl(s[d] ^ s[a], 16)
        s[c] = (s[c] + s[d]) & 0xffffffff; s[b] = _rotl(s[b] ^ s[c], 12)
        s[a] = (s[a] + s[b]) & 0xffffffff; s[d] = _rotl(s[d] ^ s[a], 8)
        s[c] = (s[c] + s[d]) & 0xffffffff; s[b] = _rotl(s[b] ^ s[c], 7)
    for _ in range(10):
        qr(0, 4, 8, 12); qr(1, 5, 9, 13); qr(2, 6, 10, 14); qr(3, 7, 11, 15)
        qr(0, 5, 10, 15); qr(1, 6, 11, 12); qr(2, 7, 8, 13); qr(3, 4, 9, 14)
    return struct.pack("<8I", *(s[0:4] + s[12:16]))


def xchacha_lock(key, nonce24, ad, plain):
    """ciphertext then the 16-byte tag"""
    return ChaCha20Poly1305(hchacha20(key, nonce24[:16])).encrypt(b"\0\0\0\0" + nonce24[16:], plain, ad)


def xchacha_unlock(key, nonce24, ad, sealed):
    return ChaCha20Poly1305(hchacha20(key, nonce24[:16])).decrypt(b"\0\0\0\0" + nonce24[16:], sealed, ad)


def link_secret(seed):
    """mt-id.h: BLAKE2b-256 keyed with the device seed over "DNILE-LINK-X25519-1\""""
    return hashlib.blake2b(b"DNILE-LINK-X25519-1", key=seed, digest_size=32).digest()


def x_pub(sk):
    return X25519PrivateKey.from_private_bytes(sk).public_key().public_bytes(*RAW)


def x_dh(sk, pk):
    return X25519PrivateKey.from_private_bytes(sk).exchange(X25519PublicKey.from_public_bytes(pk))


def link_of(seed):
    """a device's static link key (public) from its seed"""
    return x_pub(link_secret(seed))


def ed_pub(seed):
    return Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(*RAW)


def ed_sign(seed, msg):
    return Ed25519PrivateKey.from_private_bytes(seed).sign(msg)


def _k(s1, s2, e_pk, n_link, h_link):
    return hashlib.blake2b(b"DNILE-HISTSEAL1" + s1 + s2 + e_pk + n_link + h_link, digest_size=32).digest()


def seal(e, h_seed, n_link, key):
    """94.2: H's seal of the 32-byte history key for N's link key; 85 bytes"""
    h_sk = link_secret(h_seed)
    h_link, e_pk = x_pub(h_sk), x_pub(e)
    k = _k(x_dh(e, n_link), x_dh(h_sk, n_link), e_pk, n_link, h_link)
    ad = b"DNHK1" + e_pk + n_link + h_link
    return b"DNHK1" + e_pk + xchacha_lock(k, bytes(24), ad, key)


def open_(blob, n_seed, h_link):
    """94.2: N's open; the 32 bytes, or None"""
    if len(blob) != 85 or blob[:5] != b"DNHK1":
        return None
    n_sk = link_secret(n_seed)
    n_link, e_pk = x_pub(n_sk), blob[5:37]
    try:
        k = _k(x_dh(n_sk, e_pk), x_dh(n_sk, h_link), e_pk, n_link, h_link)
        return xchacha_unlock(k, bytes(24), b"DNHK1" + e_pk + n_link + h_link, blob[37:])
    except Exception:
        return None


def field13(owner_seed, device_pk):
    """directory-spec 3b.1: the owner's key, then its signature over "DNILE-OWN1" and the device key (96 bytes)"""
    return ed_pub(owner_seed) + ed_sign(owner_seed, b"DNILE-OWN1" + device_pk)


def ownrec(owner_seed, rec_pk, made):
    """3b.1: "DNOK1" | owner | recovery key | made (u64, little-endian) | the owner's signature (141 bytes)"""
    b = b"DNOK1" + ed_pub(owner_seed) + rec_pk + struct.pack("<Q", made)
    return b + ed_sign(owner_seed, b"DNILE-OWNREC1" + b)


def _dpapi_open(data):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):
        return None
    got = ctypes.string_at(out.pbData, out.cbData)
    ctypes.windll.kernel32.LocalFree(out.pbData)
    return got


def seed_of(path):
    """a key file's 32-byte seed as the engine wrote it: the plain form (64 hex), or Windows' DPAPI ("DNK1" 'D'); None
    for a keyring's item (Linux 'S', the Mac's 'K'), which the suite cannot read"""
    raw = open(path, "rb").read()
    if raw[:5] == b"DNK1D" and sys.platform == "win32":
        got = _dpapi_open(raw[5:])
        if got is None:
            return None
        raw = got
        if len(raw) == 32:
            return raw
    s = raw.strip()
    if len(s) == 64:
        try:
            return bytes.fromhex(s.decode("ascii"))
        except ValueError:
            return None
    return None


VECTOR = {"h_seed": bytes(range(0, 32)), "n_seed": bytes(range(32, 64)), "e": bytes(range(64, 96)), "key": bytes(range(96, 128))}


if __name__ == "__main__":   # the selftest's vector (histseal.h)
    v = VECTOR
    b = seal(v["e"], v["h_seed"], link_of(v["n_seed"]), v["key"])
    assert open_(b, v["n_seed"], link_of(v["h_seed"])) == v["key"]
    print("h_link", link_of(v["h_seed"]).hex())
    print("n_link", link_of(v["n_seed"]).hex())
    print("blob", b.hex())

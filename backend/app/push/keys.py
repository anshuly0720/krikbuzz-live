"""The key pair that proves to Google, Mozilla and Apple that a notification comes from us.

Web Push calls it "VAPID". The browser gets the public key when a fan turns alerts on, and
later only accepts notifications signed with the private one.
We calculate both from JWT_SECRET, so there is no extra secret to create, copy or lose. The
label below makes sure that neither key says anything about the other secret.
"""

import base64
from functools import lru_cache

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid02

# The number of possible private keys on this curve (P-256), a constant of the standard
CURVE_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


@lru_cache
def vapid(secret: str) -> Vapid02:
    # 48 bytes instead of 32, so that every possible key is equally likely
    material = HKDF(SHA256(), 48, salt=None, info=b"krikbuzz web push v1").derive(secret.encode())
    number = int.from_bytes(material) % (CURVE_ORDER - 1) + 1
    return Vapid02(ec.derive_private_key(number, ec.SECP256R1()))


def public_key(secret: str) -> str:
    """In the form that browsers want as `applicationServerKey`."""
    point = vapid(secret).public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return to_base64url(point)


def to_base64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def from_base64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))

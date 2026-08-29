from __future__ import annotations

import base64
import datetime
from urllib.parse import urlparse

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa


def load_private_key(path: str):
    with open(path, "rb") as handle:
        return serialization.load_pem_private_key(handle.read(), password=None)


def sign(private_key: rsa.RSAPrivateKey, method: str, path: str, timestamp_ms: str | None = None) -> dict[str, str]:
    ts = timestamp_ms or str(int(datetime.datetime.now().timestamp() * 1000))
    sign_path = path.split("?")[0]
    message = f"{ts}{method.upper()}{sign_path}".encode()
    signature = private_key.sign(
        message,
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256(),
    )
    return {
        "KALSHI-ACCESS-TIMESTAMP": ts,
        "KALSHI-ACCESS-SIGNATURE": base64.b64encode(signature).decode(),
    }


def auth_headers(api_key_id: str, private_key: rsa.RSAPrivateKey, method: str, url: str) -> dict[str, str]:
    path = urlparse(url).path
    headers = sign(private_key, method, path)
    headers["KALSHI-ACCESS-KEY"] = api_key_id
    return headers

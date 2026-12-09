"""Offline license verification primitive. Not wired to edition entitlements.
The publisher retains the private key; distributions contain only a public key.
"""

import base64
import json
import time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


class InvalidLicense(ValueError):
    pass


def verify_license(document: str, public_key: str, audience: str) -> dict:
    try:
        if len(document) > 16384:
            raise ValueError("oversized")
        envelope = json.loads(document)
        payload = base64.b64decode(envelope["payload"], validate=True)
        signature = base64.b64decode(envelope["signature"], validate=True)
        Ed25519PublicKey.from_public_bytes(
            base64.b64decode(public_key, validate=True)
        ).verify(signature, payload)
        claims = json.loads(payload)
        if claims["audience"] != audience or claims["edition"] not in (
            "professional",
            "enterprise",
        ):
            raise ValueError("invalid claims")
        if (
            not isinstance(claims["expires_at"], (int, float))
            or claims["expires_at"] <= time.time()
        ):
            raise ValueError("expired")
        return claims
    except Exception as exc:
        raise InvalidLicense(
            "License signature, claims, or expiration invalid."
        ) from exc

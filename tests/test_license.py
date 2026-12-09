import json, base64, time
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from gateway.licensing import verify_license, InvalidLicense


def test_signed_license_tamper_and_expiration():
    key = Ed25519PrivateKey.generate()
    public = base64.b64encode(key.public_key().public_bytes_raw()).decode()

    def envelope(claims):
        p = json.dumps(claims).encode()
        return json.dumps(
            {
                "payload": base64.b64encode(p).decode(),
                "signature": base64.b64encode(key.sign(p)).decode(),
            }
        )

    claims = {
        "edition": "enterprise",
        "audience": "deployment-1",
        "expires_at": time.time() + 3600,
    }
    doc = envelope(claims)
    assert verify_license(doc, public, "deployment-1")["edition"] == "enterprise"
    with pytest.raises(InvalidLicense):
        verify_license(doc, public, "another-deployment")
    with pytest.raises(InvalidLicense):
        verify_license(envelope({**claims, "expires_at": 0}), public, "deployment-1")
    tampered = json.loads(doc)
    tampered["payload"] = base64.b64encode(b"{}").decode()
    with pytest.raises(InvalidLicense):
        verify_license(json.dumps(tampered), public, "deployment-1")

import pytest

from app.security.hmac_auth import verify_headers
from fastapi import HTTPException


def test_bad_signature():
    with pytest.raises(HTTPException):
        verify_headers(
            "GET",
            "/p",
            b"",
            {
                "X-Lobn-Timestamp": str(int(__import__("time").time())),
                "X-Lobn-Nonce": "a",
                "X-Lobn-Signature": "x",
            },
            secret="test-secret",
        )

import sys

import pytest

from immersionvault.secrets_store import SecretError, protect, unprotect

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")


def test_round_trip_hides_the_secret():
    token = protect("AIza-secret é")
    assert "secret" not in token and token != "AIza-secret é"
    assert unprotect(token) == "AIza-secret é"


def test_garbage_token_raises():
    with pytest.raises(SecretError):
        unprotect("bm90IGEgYmxvYg==")  # valid base64, not a DPAPI blob


def test_invalid_base64_raises():
    with pytest.raises(SecretError):
        unprotect("***")

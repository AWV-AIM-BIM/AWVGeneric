import tempfile, os
from pathlib import Path

from API.auth.cert import CertRequester


def test_cert_requester_init():
    fd, cert = tempfile.mkstemp(suffix=".pem")
    os.close(fd)
    fd2, key = tempfile.mkstemp(suffix=".pem")
    os.close(fd2)
    try:
        r = CertRequester(cert_path=cert, key_path=key)
        assert r.cert_path == cert
    finally:
        Path(cert).unlink()
        Path(key).unlink()


def test_cert_requester_modify_kwargs():
    kwargs = {}
    res = CertRequester.modify_kwargs_for_bearer_token(kwargs)
    assert res["headers"]["Content-Type"] == "application/vnd.awv.eminfra.v1+json"

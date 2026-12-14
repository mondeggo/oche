import hashlib
import json

import pytest

from app.core.integrations.autodarts.release import AD_BASE, discover_autodarts


def feed(version: str, digest: str = "a" * 64) -> dict:
    name = f"autodarts_{version}_linux-arm64.tar.gz"
    return {"platforms": {"linux-arm64": {"version": version, "files": [
        {"name": name, "kind": "archive", "size": 3, "url": AD_BASE + name, "sha256": digest}]}}}


def answering(data: dict):
    def download(url, destination, limit):
        destination.write_text(json.dumps(data))
        return hashlib.sha256(destination.read_bytes()).hexdigest()
    return download


@pytest.mark.parametrize("version", ["2.1.0", "3.0.1", "10.2.33"])
def test_every_stable_version_is_offered(version):
    release = discover_autodarts(answering(feed(version)), "arm64")
    assert release["version"] == version
    assert release["url"] == f"{AD_BASE}autodarts_{version}_linux-arm64.tar.gz"


@pytest.mark.parametrize("version", ["3.0", "3.0.1-beta", "../3.0.1", ""])
def test_a_version_that_is_not_plain_numbers_is_refused(version):
    with pytest.raises(ValueError):
        discover_autodarts(answering(feed(version)), "arm64")

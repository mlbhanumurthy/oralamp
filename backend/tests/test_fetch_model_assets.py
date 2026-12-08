import hashlib
import io

import pytest

import fetch_model_assets


def test_fetch_model_asset_verifies_and_saves_download(monkeypatch, tmp_path):
    content = b"model content"
    monkeypatch.setattr(fetch_model_assets, "WEIGHTS_DIR", tmp_path)
    monkeypatch.setattr(
        fetch_model_assets, "urlopen", lambda url, timeout: io.BytesIO(content)
    )

    fetch_model_assets.fetch_asset(
        "model.keras", len(content), hashlib.sha256(content).hexdigest()
    )

    assert (tmp_path / "model.keras").read_bytes() == content


def test_fetch_model_asset_rejects_invalid_download(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch_model_assets, "WEIGHTS_DIR", tmp_path)
    monkeypatch.setattr(
        fetch_model_assets, "urlopen", lambda url, timeout: io.BytesIO(b"wrong")
    )

    with pytest.raises(RuntimeError, match="failed verification"):
        fetch_model_assets.fetch_asset(
            "model.keras", 7, hashlib.sha256(b"correct").hexdigest()
        )

    assert list(tmp_path.iterdir()) == []

import hashlib
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen


WEIGHTS_DIR = Path(__file__).parent / "ml" / "weights"
ASSET_REF = "main"
ASSETS = {
    "hybrid_convnext_effv2_attention_BEST.keras": (
        438_620_055,
        "e368c34f4579a5e66e2c3eca6800fa59a9f1304c28ace79bed1f9bdc97c1cb9a",
    ),
    "hybrid_convnext_effv2_attention_gate_reference.npy": (
        4_856_960,
        "7d820fdb42531e1ffba72390edc6295785e9d0e588c5aebe0555e12f3341c827",
    ),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_asset(name: str, expected_size: int, expected_sha256: str) -> None:
    destination = WEIGHTS_DIR / name
    if (
        destination.is_file()
        and destination.stat().st_size == expected_size
        and sha256_file(destination) == expected_sha256
    ):
        return

    url = (
        f"https://media.githubusercontent.com/media/mlbhanumurthy/oralamp/"
        f"{ASSET_REF}/backend/ml/weights/{name}"
    )
    temporary_path = None
    try:
        with urlopen(url, timeout=60) as response:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=WEIGHTS_DIR, delete=False
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                digest = hashlib.sha256()
                size = 0
                while chunk := response.read(1024 * 1024):
                    temporary_file.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)

        if size != expected_size or digest.hexdigest() != expected_sha256:
            raise RuntimeError(f"Downloaded model asset failed verification: {name}")

        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def main() -> None:
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
    for name, (expected_size, expected_sha256) in ASSETS.items():
        fetch_asset(name, expected_size, expected_sha256)


if __name__ == "__main__":
    main()

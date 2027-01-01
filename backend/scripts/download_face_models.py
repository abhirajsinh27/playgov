import hashlib
from pathlib import Path
from urllib.request import urlopen


MODEL_DIR = Path(__file__).resolve().parents[1] / "models" / "face"
MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    ),
    "face_recognition_sface_2021dec.onnx": (
        "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    ),
}
LICENSES = {
    "LICENSE-YUNET.txt": "https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_detection_yunet/LICENSE",
    "LICENSE-SFACE.txt": "https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_recognition_sface/LICENSE",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as model_file:
        for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_model(name: str, url: str, expected_hash: str) -> None:
    target = MODEL_DIR / name
    if target.is_file() and sha256(target) == expected_hash:
        print(f"Verified existing model: {name}")
        return

    temporary = target.with_suffix(target.suffix + ".download")
    digest = hashlib.sha256()
    try:
        with urlopen(url, timeout=60) as response, temporary.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != expected_hash:
            raise RuntimeError(f"SHA-256 verification failed for {name}")
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Downloaded and verified: {name}")


def download_license(name: str, url: str) -> None:
    target = MODEL_DIR / name
    with urlopen(url, timeout=30) as response:
        target.write_bytes(response.read())
    print(f"Saved license: {name}")


def main() -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for name, (url, expected_hash) in MODELS.items():
        download_model(name, url, expected_hash)
    for name, url in LICENSES.items():
        download_license(name, url)


if __name__ == "__main__":
    main()

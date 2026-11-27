"""Download only the files needed for offline inference."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256 as hash_sha256
from pathlib import Path
import subprocess
import sys

from .config import FACE_DETECTOR, FACE_MODEL, POSE_MODEL, TRANSCRIPT_MODEL, VOICE_MODEL, models_dir

HSE = ("https://raw.githubusercontent.com/HSE-asavchenko/face-emotion-recognition/"
       "af833487321c3efdcb1768a91a6c656a1986fdf6/models/affectnet_emotions/onnx")
YUNET = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet"
POSE = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
        "pose_landmarker_lite/float16/1")
VOICE = ("https://huggingface.co/emotion2vec/emotion2vec_plus_base/resolve/"
         "b318240bfe67db81a8c572ecb37ce9c3759b81c9")
SENSE = ("https://huggingface.co/FunAudioLLM/SenseVoiceSmall/resolve/"
         "3847d57b6bdf2dd8875cb1508d2af43d80a16bf7")

ASSETS = (
    (FACE_MODEL, f"{HSE}/{FACE_MODEL}", 16039595,
     "fa07e841fd06c7a67ee651ea4e6e4a3a2bb5695f47b37a7da50492526f59c898"),
    (FACE_DETECTOR, f"{YUNET}/{FACE_DETECTOR}", 232589,
     "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    (POSE_MODEL, f"{POSE}/{POSE_MODEL}", 5777746,
     "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"),
    (f"{VOICE_MODEL}/configuration.json", f"{VOICE}/configuration.json", 343, None),
    (f"{VOICE_MODEL}/config.yaml", f"{VOICE}/config.yaml", 3170, None),
    (f"{VOICE_MODEL}/tokens.txt", f"{VOICE}/tokens.txt", 119, None),
    (f"{VOICE_MODEL}/model.pt", f"{VOICE}/model.pt", 1118245678,
     "60710b5aae1dbe69bdac8920028fb05882d4314fd09031922b4b61ee9e7aadbd"),
    (f"{TRANSCRIPT_MODEL}/configuration.json", f"{SENSE}/configuration.json", 396, None),
    (f"{TRANSCRIPT_MODEL}/config.yaml", f"{SENSE}/config.yaml", 1855, None),
    (f"{TRANSCRIPT_MODEL}/am.mvn", f"{SENSE}/am.mvn", 11203, None),
    (f"{TRANSCRIPT_MODEL}/chn_jpn_yue_eng_ko_spectok.bpe.model",
     f"{SENSE}/chn_jpn_yue_eng_ko_spectok.bpe.model", 377341,
     "aa87f86064c3730d799ddf7af3c04659151102cba548bce325cf06ba4da4e6a8"),
    (f"{TRANSCRIPT_MODEL}/model.pt", f"{SENSE}/model.pt", 936291369,
     "833ca2dcfdf8ec91bd4f31cfac36d6124e0c459074d5e909aec9cabe6204a3ea"),
)


def matches(path: Path, size: int, sha256: str | None) -> bool:
    if not path.is_file() or path.stat().st_size != size:
        return False
    if sha256:
        digest = hash_sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest() == sha256
    return True


def fetch(root: Path, asset: tuple) -> None:
    filename, url, size, sha256 = asset
    path = root / filename
    if matches(path, size, sha256):
        print(f"已校验 {filename}", flush=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.part")
    if partial.is_file() and partial.stat().st_size >= size:
        if matches(partial, size, sha256):
            partial.replace(path)
            return
        partial.unlink()
    print(f"下载 {filename}", flush=True)
    outcome = subprocess.run(
        ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3",
         "--connect-timeout", "20", "--speed-limit", "1024", "--speed-time", "60",
         "--continue-at", "-", "--output", str(partial), url],
        check=False,
    )
    if outcome.returncode in {33, 36}:
        # Some hosts reject a resumed range. Retry this file from byte zero.
        partial.unlink(missing_ok=True)
        subprocess.run(
            ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3",
             "--connect-timeout", "20", "--output", str(partial), url],
            check=True,
        )
    elif outcome.returncode:
        outcome.check_returncode()
    if not matches(partial, size, sha256):
        partial.unlink(missing_ok=True)
        raise ValueError(f"{filename} 文件校验失败，请重新执行下载命令")
    partial.replace(path)


def main() -> int:
    root = models_dir()
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda asset: fetch(root, asset), ASSETS))
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        print(f"模型准备失败: {error}", file=sys.stderr)
        return 1
    print(f"模型目录 {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

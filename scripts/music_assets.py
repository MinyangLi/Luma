"""Restore missing local music from catalogue sources; never upload these assets."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

LIBRARY = Path(__file__).resolve().parents[1] / "luma-agent/data/music-library"


def destination(relative):
    path = (LIBRARY / relative).resolve()
    if LIBRARY.resolve() not in path.parents:
        raise ValueError("Audio path must remain inside the music library")
    return path


def matches(path, digest):
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest


def download(track):
    path = destination(track["file"])
    if matches(path, track["sha256"]):
        print("已校验", track["id"])
        return
    if path.exists():
        raise ValueError(f"{path.name} 已存在但校验不匹配；请先检查，脚本不会覆盖")
    if track.get("playback_alternative"):
        alt = track["playback_alternative"]
        if matches(destination(alt["file"]), alt["sha256"]):
            print("播放版本已就绪", track["id"])
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    request = Request(track["url"], headers={"User-Agent": "Luma-local-assets/1.0"})
    try:
        size = 0
        with urlopen(request, timeout=60) as response, partial.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > 80 * 1024 * 1024:
                    raise ValueError("Download exceeds the expected audio size")
                output.write(chunk)
        if not matches(partial, track["sha256"]):
            raise ValueError("音源内容已变化，SHA-256 不匹配；请核对来源页面")
        partial.replace(path)
        print("下载并校验完成", track["id"])
    finally:
        partial.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="Show track availability and source pages")
    parser.add_argument("--download-missing", action="store_true", help="Fetch missing local audio after reviewing its source terms")
    args = parser.parse_args()
    tracks = json.loads((LIBRARY / "catalog.json").read_text())["tracks"]
    if not args.download_missing:
        for track in tracks:
            playback = track.get("playback_alternative", track)
            available = destination(playback["file"]).is_file()
            print(f"{'就绪' if available else '缺失'} {track['id']} | {track['source']}")
        return 0
    print("音乐保留原来源使用条件；这些下载文件仅保存在本机，不进入 Git。")
    failures = 0
    for track in tracks:
        try:
            download(track)
        except Exception as error:
            failures += 1
            print(f"{track['id']}: {error}\n来源: {track['source']}")
    print("准备完成。重启 Luma 后读取可用曲库。" if not failures else "部分音源未能下载；已就绪的曲目仍可使用。")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())

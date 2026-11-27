from dataclasses import dataclass
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess

import numpy as np

from .config import AUDIO_RATE, DECODE_TIMEOUT, FRAME_SIZE, MAX_BYTES, MAX_SECONDS, MIN_SECONDS, VIDEO_FPS
from .contracts import AnalysisError

FRAME_INFO = re.compile(r"\bn:\s*\d+.*?\bpts_time:(\S+).*?\bs:(\d+)x(\d+)")
VIDEO_FORMATS = "mov,matroska,webm"
PROBE_FORMATS = VIDEO_FORMATS + ",wav,mp3,aac,flac,ogg"


@dataclass(frozen=True)
class Frame:
    time: float
    bgr: np.ndarray


@dataclass(frozen=True)
class Clip:
    frames: list[Frame]
    pcm: bytes


def number(value: object) -> float | None:
    try:
        parsed = float(value)
    except (ValueError, TypeError):
        return None
    return parsed if math.isfinite(parsed) else None


def webm_doctype(path: Path) -> bytes | None:
    """Find DocType in the EBML header. FFprobe lists WebM and Matroska together."""
    with path.open("rb") as stream:
        header = stream.read(4096)
    if not header.startswith(b"\x1aE\xdf\xa3"):
        return None

    def vint(offset: int, keep_marker: bool = False) -> tuple[int, int]:
        first = header[offset]
        count = 9 - first.bit_length()
        if first == 0 or offset + count > len(header):
            raise ValueError
        value = int.from_bytes(header[offset:offset + count], "big")
        return (value if keep_marker else value ^ (1 << (7 * count))), offset + count

    try:
        size, offset = vint(4)
        limit = min(offset + size, len(header))
        while offset < limit:
            field, offset = vint(offset, keep_marker=True)
            size, offset = vint(offset)
            if field == 0x4282:
                return header[offset:offset + size]
            offset += size
    except (IndexError, ValueError):
        return None
    return None


class Decoder:
    def __init__(self):
        self.ffmpeg = self._binary("FFMPEG", "ffmpeg")
        self.ffprobe = self._binary("FFPROBE", "ffprobe")

    @staticmethod
    def _binary(setting: str, name: str) -> str:
        binary = shutil.which(os.environ.get(setting, name))
        if binary:
            try:
                subprocess.run([binary, "-version"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=5, check=True)
                return binary
            except (OSError, subprocess.SubprocessError):
                pass
        raise AnalysisError("SERVICE_UNAVAILABLE", f"{name} 不可用，请激活项目 Conda 环境")

    @staticmethod
    def _run(args: list[str]) -> subprocess.CompletedProcess:
        try:
            output = subprocess.run(args, capture_output=True, timeout=DECODE_TIMEOUT)
        except subprocess.TimeoutExpired as error:
            raise AnalysisError("INVALID_CLIP", "音视频解码超时") from error
        except OSError as error:
            raise AnalysisError("SERVICE_UNAVAILABLE", "无法启动 FFmpeg 或 FFprobe") from error
        if output.returncode:
            if output.returncode < 0:
                raise AnalysisError("SERVICE_UNAVAILABLE", "FFmpeg 或 FFprobe 进程异常退出")
            if b"Format not on whitelist" in output.stderr:
                raise AnalysisError("UNSUPPORTED_FORMAT", "仅支持 MP4 和 WebM")
            raise AnalysisError("INVALID_CLIP", "无法读取或完整解码片段")
        return output

    def _probe(self, path: Path, *options: str) -> dict:
        output = self._run([self.ffprobe, "-v", "error", "-protocol_whitelist", "file",
                            "-format_whitelist", PROBE_FORMATS,
                            *options, "-of", "json", str(path)])
        if output.stderr:
            raise AnalysisError("INVALID_CLIP", "无法读取或完整解码片段")
        return json.loads(output.stdout)

    def _timing(self, path: Path, video: dict) -> tuple[float, float]:
        start = number(video.get("start_time"))
        duration = number(video.get("duration"))
        if duration is not None and duration > 0:
            return start or 0.0, duration

        # Streaming WebM upload blobs often omit both stream and container duration.
        probe = self._probe(path, "-select_streams", str(video["index"]), "-show_packets",
                            "-show_entries", "packet=pts_time,duration_time")
        packets = sorted(
            (pts, number(packet.get("duration_time")) or 0.0)
            for packet in probe.get("packets", [])
            if (pts := number(packet.get("pts_time"))) is not None
        )
        if not packets:
            raise AnalysisError("INVALID_CLIP", "视频轨没有可用的时间戳")
        gaps = [b[0] - a[0] for a, b in zip(packets, packets[1:]) if b[0] > a[0]]
        try:
            frame_period = float(1 / Fraction(video["avg_frame_rate"]))
        except (KeyError, ValueError, ZeroDivisionError):
            frame_period = median(gaps) if gaps else 0.0
        end = max(pts + (length if length > 0 else frame_period) for pts, length in packets)
        first = packets[0][0]
        return first, end - first

    def decode(self, path: Path) -> Clip:
        meta = self._probe(path, "-show_format", "-show_streams")
        streams = meta.get("streams", [])
        video = next((s for s in streams if s["codec_type"] == "video"
                      and not s.get("disposition", {}).get("attached_pic")), None)
        audio = next((s for s in streams if s["codec_type"] == "audio"), None)
        if video is None and audio is not None:
            raise AnalysisError("INVALID_CLIP", "片段必须有视频轨")

        container = meta.get("format", {})
        formats = set(container.get("format_name", "").split(","))
        if "webm" in formats:
            if webm_doctype(path) != b"webm":
                raise AnalysisError("UNSUPPORTED_FORMAT", "仅支持 MP4 和 WebM")
        elif "mp4" not in formats or container.get("tags", {}).get("major_brand", "").lower().startswith(
            ("qt", "3gp", "3g2", "m4a")
        ):
            raise AnalysisError("UNSUPPORTED_FORMAT", "仅支持 MP4 和 WebM")

        if video is None:
            raise AnalysisError("INVALID_CLIP", "片段必须有视频轨")
        start, duration = self._timing(path, video)
        container_duration = number(container.get("duration"))
        # Container duration may include a few milliseconds of AAC/Opus padding.
        if (not MIN_SECONDS - 1e-6 <= duration <= MAX_SECONDS + 1e-6
                or (container_duration is not None and container_duration > MAX_SECONDS + 0.025)):
            raise AnalysisError("INVALID_CLIP", "视频时长须在 2 至 10 秒之间")

        frames = self._frames(path, video["index"], duration)
        pcm = self._audio(path, audio, start, duration) if audio is not None else b""
        return Clip(frames, pcm)

    def _frames(self, path: Path, index: int, duration: float) -> list[Frame]:
        # FFmpeg applies display-matrix rotation before these filters.
        # Select the first actual frame in each time bucket and retain its PTS.
        filters = (
            f"setpts=PTS-STARTPTS,select='isnan(prev_selected_t)+"
            f"gt(floor((t+0.000001)*{VIDEO_FPS}),floor((prev_selected_t+0.000001)*{VIDEO_FPS}))',"
            f"scale=w='min({FRAME_SIZE},iw)':h='min({FRAME_SIZE},ih)':"
            "force_original_aspect_ratio=decrease,format=bgr24,showinfo"
        )
        output = self._run([
            self.ffmpeg, "-nostdin", "-hide_banner", "-v", "info", "-xerror",
            "-protocol_whitelist", "file", "-format_whitelist", VIDEO_FORMATS,
            "-err_detect", "explode", "-threads", "2", "-i", str(path),
            "-map", f"0:{index}", "-an", "-sn", "-dn", "-filter_threads", "2", "-vf", filters,
            "-fps_mode", "passthrough", "-t", str(MAX_SECONDS + 0.25),
            "-c:v", "rawvideo", "-threads:v", "1", "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1",
        ])
        records = FRAME_INFO.findall(output.stderr.decode(errors="replace"))
        pixels = memoryview(output.stdout)
        frames = []
        offset = 0
        sizes = {(width, height) for _, width, height in records}
        if len(sizes) != 1 or b"File ended prematurely" in output.stderr:
            raise AnalysisError("INVALID_CLIP", "视频帧缺失、损坏或尺寸发生变化")
        # showinfo may observe filtered frames after the output time limit.
        for stamp, width, height in records:
            timestamp = number(stamp)
            w, h = int(width), int(height)
            end = offset + w * h * 3
            if end > len(pixels):
                break
            if timestamp is None or (frames and timestamp <= frames[-1].time):
                raise AnalysisError("INVALID_CLIP", "视频帧时间戳异常")
            frame = np.frombuffer(pixels[offset:end], dtype=np.uint8).reshape(h, w, 3)
            frames.append(Frame(timestamp, frame))
            offset = end
        if not frames or offset != len(pixels) or frames[-1].time > duration + 0.25:
            raise AnalysisError("INVALID_CLIP", "视频帧与片段时长不一致")
        return frames

    def _audio(self, path: Path, audio: dict, start: float, duration: float) -> bytes:
        result = self._run([
            self.ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-xerror",
            "-protocol_whitelist", "file", "-format_whitelist", VIDEO_FORMATS,
            "-err_detect", "explode", "-i", str(path),
            "-map", f"0:{audio['index']}", "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(AUDIO_RATE),
            "-copyts", "-af", f"atrim=start={start:.9f}:end={start + duration:.9f},asetpts=PTS-STARTPTS",
            "-t", str(duration), "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1",
        ])
        if result.stderr:
            raise AnalysisError("INVALID_CLIP", "音轨解码失败")
        return result.stdout


def check_file(path: Path) -> None:
    if not path.is_file():
        raise AnalysisError("INVALID_CLIP", "无法读取片段文件")
    if path.stat().st_size > MAX_BYTES:
        raise AnalysisError("FILE_TOO_LARGE", "片段超过 20 MiB")

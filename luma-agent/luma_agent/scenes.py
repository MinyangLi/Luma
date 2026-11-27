"""Locally rendered reference images, paired with exact renderer parameters."""
import base64
import hashlib
import json
import re
from pathlib import Path
from uuid import uuid4

from . import schema
from .storage import encode

BASE = {"brightness": 65, "temperature": 4000, "color": "#EDC58C"}
REFERENCE_LIGHTS = {
    "baseline": BASE,
    **{"brightness-" + str(b): {**BASE, "brightness": b} for b in (10, 55, 100)},
    **{"temperature-" + str(t): {**BASE, "temperature": t} for t in (2200, 6500)},
    "accent-warm": {**BASE, "color": "#FF8855"},
    "accent-cool": {**BASE, "color": "#6F9DFF"},
}
PARAMETER_CONTRACT = {
    "brightness": {"range": [10, 100], "unit": "renderer percent (not lux)",
        "meaning": "值越高，全局与主灯越亮；最终观感受相机曝光、材质、分区强度影响，必须对照参考图。",
        "renderer_mapping": "b=value/100; main=(2+24*b)*ambient; task=(3+27*b)*task; sun=0.12+1.45*b"},
    "temperature": {"range": [2200, 6500], "unit": "K", "step": 100,
        "meaning": "2200偏暖黄，4000中性偏暖，6500偏冷白；改变主灯/阅读灯的颜色，不是亮度。"},
    "color": {"format": "#RRGGBB", "meaning": "氛围灯、沙发反射光与少量墙面染色；不是把整个房间涂成此颜色。可自由选合法RGB。"},
    "baseline": BASE,
    "reference_policy": "参考图是标尺，不是候选方案；输出可以处在参考值之间。三项参数可以独立决定。",
    "uncontrolled": "分区强度、布局、相机由render_context描述，本次模型只输出brightness/temperature/color。",
}


class SceneStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def context(value, room):
        context = schema.object_value(value, "render_context")
        schema.require(context.get("room") == room, "参考图房间与当前场景不一致", 409)
        schema.require(context.get("renderer") == "luma-v3-1", "参考图渲染器版本无效")
        zones = schema.object_value(context.get("zones"), "zones")
        for key in ("ambient", "task", "accent"):
            schema.number(zones.get(key), 0, 2, key)
        schema.require(len(encode(context)) <= 4096, "render_context 过大")
        return context

    def save(self, user, sid, actual, room, raw):
        frames = raw.get("frames")
        context = self.context(raw.get("render_context"), room)
        expected = {"current": actual, **REFERENCE_LIGHTS}
        schema.require(isinstance(frames, list) and len(frames) == len(expected), "需要当前图和8张参数参考图")
        checked, seen = [], set()
        for frame in frames:
            schema.object_value(frame, "frame")
            key = frame.get("id")
            schema.require(isinstance(key, str) and key in expected and key not in seen, "参考图编号缺失或重复")
            light = schema.light(frame.get("light"))
            schema.require(light == schema.light(expected[key]), "参考图参数与标尺或当前场景不一致", 409)
            data = frame.get("data_url")
            schema.require(isinstance(data, str) and len(data) <= 1400000, "参考图格式或大小无效")
            prefix, separator, encoded = data.partition(",")
            schema.require(separator and prefix in ("data:image/jpeg;base64", "data:image/png;base64"), "仅接受JPEG/PNG图片")
            try:
                binary = base64.b64decode(encoded, validate=True)
            except ValueError:
                raise schema.ValidationError("参考图base64无效") from None
            jpeg = prefix == "data:image/jpeg;base64"
            schema.require(binary.startswith(b"\xff\xd8\xff" if jpeg else b"\x89PNG\r\n\x1a\n"), "参考图文件头无效")
            digest = hashlib.sha256(binary).hexdigest()
            filename = digest + (".jpg" if jpeg else ".png")
            checked.append(({"id": key, "light": light, "filename": filename,
                             "url": "/api/scene-images/" + filename}, binary))
            seen.add(key)
        # Validate the entire bundle before persisting any of its files.
        for frame, binary in checked:
            (self.directory / frame["filename"]).write_bytes(binary)
        bundle = {"id": "scene_" + uuid4().hex, "user_id": user, "session_id": sid,
                  "render_context": context, "frames": [frame for frame, _ in checked]}
        (self.directory / (bundle["id"] + ".json")).write_text(encode(bundle))
        return bundle

    def load(self, reference_id, user):
        schema.require(isinstance(reference_id, str) and re.fullmatch(r"scene_[a-f0-9]{32}", reference_id), "缺少有效的场景参考图编号")
        path = self.directory / (reference_id + ".json")
        schema.require(path.is_file(), "找不到场景参考图", 404)
        bundle = json.loads(path.read_text())
        schema.require(bundle["user_id"] == user, "场景参考图不属于此用户", 403)
        return bundle

    def images(self, bundle):
        images = []
        for frame in bundle["frames"]:
            path = self.directory / frame["filename"]
            mime = "image/jpeg" if path.suffix == ".jpg" else "image/png"
            images.append({"metadata": {"image_id": frame["id"], "light": frame["light"],
                                        "render_context": bundle["render_context"]},
                           "data_url": "data:" + mime + ";base64," + base64.b64encode(path.read_bytes()).decode()})
        return images

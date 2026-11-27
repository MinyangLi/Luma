"""Forward the three selected demo clips to the local A service."""
import json
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from .config import ROOT
from .schema import ValidationError, object_value, perception, require


def analyze_video(raw):
    object_value(raw, "request")
    directory = ROOT / "results/emotion-candidates"
    selected = json.loads((directory / "selected-demo-inputs.json").read_text())
    names = {row["filename"] for row in selected["selected"]}
    filename = raw.get("filename")
    require(isinstance(filename, str) and filename in names, "请选择已下载的三段演示视频", 400)
    request_id = str(uuid4())
    boundary = "Luma" + uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="request_id"\r\n\r\n{request_id}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="clip"; filename="{filename}"\r\n'
            'Content-Type: video/mp4\r\n\r\n').encode()
    body += (directory / filename).read_bytes() + f'\r\n--{boundary}--\r\n'.encode()
    request = Request("http://127.0.0.1:8765/api/v1/emotion/analyze", data=body,
                      headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    try:
        with urlopen(request, timeout=120) as response:
            result = perception(json.load(response))
    except (URLError, TimeoutError, OSError) as error:
        raise ValidationError("A 情绪服务调用失败，请检查本机 8765 服务", 502) from error
    require(result["request_id"] == request_id, "A 返回了不匹配的请求编号", 502)
    return {"filename": filename, "perception": result, "source": "local_emotion_api"}


def publish_video_results(raw, simulation):
    """Publish only completed sessions; never fabricate a successful scene."""
    object_value(raw, "request")
    ids = object_value(raw.get("sessions"), "sessions")
    directory = ROOT / "results/video-demo"
    cases = json.loads((directory / "cases.json").read_text())
    require(set(ids) == {case["id"] for case in cases}, "需要三组完整的会话")
    base = {"brightness": 65, "temperature": 4000, "color": "#EDC58C"}
    records = []
    for case in cases:
        state = simulation.state(ids[case["id"]])
        result = state.get("agent_result") or {}
        require(state["user_id"] == case["user_id"], "会话与演示输入不匹配")
        require(state["analysis"]["status"] == "ready" and result.get("engine") == "vision_llm", "模型尚未完成真实决策", 409)
        require(result["audit"]["image_count"] == 9, "缺少九张场景参考图")
        require(result["audit"]["model_input"]["context"]["perception"] == state["perception"], "感知与模型输入不一致")
        if result["decision"] == "propose":
            require(state["command"] and state["command"]["status"] == "applied", "场景尚未确认执行", 409)
            require(state["actual_light"] == result["target"] == state["command"]["target"], "实际场景与建议不一致")
        else:
            require(state["actual_light"] == base, "保持状态应显示 Reference")
        require(not state["rated_commands"] and not state["memory_jobs"], "演示会话不可包含偏好评分")
        records.append({"case": {**case, "perception": state["perception"]}, "session_id": state["session_id"],
                        "reference": base, "actual_light": state["actual_light"], "applied_command": state["command"],
                        "render_context": state["scene_references"]["render_context"],
                        "decision": result, "playback_transition_ms": 0})
    manifest = {"description": "RAVDESS video -> local A -> Qwen with nine rendered references -> verified scene.",
                "reference": base, "feedback_submitted": False, "playback_transition_ms": 0,
                "views": ["overview", "immersive"], "cases": records}
    pending = directory / "results.pending.json"
    pending.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    pending.replace(directory / "results.json")
    return {"url": "/results/video-demo/", "case_count": len(records)}

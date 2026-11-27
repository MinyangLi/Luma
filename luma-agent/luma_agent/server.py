import argparse
import json
import mimetypes
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .agent import Agent
from .config import ROOT, Config, load_env
from .schema import ValidationError
from .storage import Store
from .simulation import Simulation
from .scenes import REFERENCE_LIGHTS
from .demo_inputs import analyze_video, publish_video_results
from .recordings import analyze_recording, MAX_UPLOAD_BYTES


def handler_for(agent, simulation=None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Luma/1.0"

        def log_message(self, format, *args):
            # Do not print user inputs, keys, or query parameters.
            pass

        def send_json(self, value, status=200):
            self.send_bytes(json.dumps(value, ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8", status)

        def send_bytes(self, content, content_type, status=200):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            path = urlparse(self.path).path
            try:
                if path in ("/api/health", "/health"):
                    self.send_json({"status": "ready", "decision_engine": "vision_llm" if agent.config.vision_enabled else "configuration_required",
                                    "decision": "visual-feedback-agent-v2", "simulation": "luma-v3", "retrieval": "hybrid" if agent.config.embedding_enabled else "bm25",
                                    "model": agent.config.vision_model, "vision_ready": agent.config.vision_enabled,
                                    "reflection_model": agent.config.llm_model or None})
                elif path == "/api/scene-reference-lights":
                    self.send_json(REFERENCE_LIGHTS)
                elif path == "/api/music/catalog":
                    self.send_json({"tracks": agent.music.catalogue()})
                elif path.startswith("/api/music/audio/"):
                    track = agent.music.tracks.get(path.rsplit("/", 1)[-1])
                    if not track:
                        raise ValidationError("曲目不存在", 404)
                    from pathlib import Path
                    file = Path(track["file"])
                    content_type = {".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".ogg": "audio/ogg"}.get(file.suffix)
                    self.send_video(file, content_type or "application/octet-stream")
                elif path.startswith("/api/scene-images/"):
                    name = path.rsplit("/", 1)[-1]
                    if not re.fullmatch(r"[a-f0-9]{64}\.(jpg|png)", name):
                        raise ValidationError("图片编号无效", 404)
                    file = agent.scenes.directory / name
                    if not file.is_file():
                        raise ValidationError("图片不存在", 404)
                    self.send_bytes(file.read_bytes(), mimetypes.guess_type(name)[0])
                elif simulation and path in ("/v1/state", "/v1/export"):
                    sid = parse_qs(urlparse(self.path).query).get("session_id", [""])[0]
                    self.send_json(simulation.export(sid) if path.endswith("export") else simulation.state(sid))
                elif path == "/api/agent/memories":
                    user = parse_qs(urlparse(self.path).query).get("user_id", [""])[0]
                    self.send_json(agent.memories(user))
                elif path in ("/", "/index.html") or path.startswith("/v3/"):
                    name = "index.html" if path in ("/", "/index.html", "/v3/") else path[4:]
                    allowed = {"index.html", "bundle.js", "figure-demo.bundle.js", "comparison-demo.bundle.js", "style.css", "integration.css", "samples.json", "assets/NotoSansSC.ttf", "THIRD_PARTY_NOTICES.md"}
                    if name not in allowed:
                        self.send_json({"error": "找不到此路径"}, 404); return
                    file = ROOT / "web/v3" / name
                    self.send_bytes(file.read_bytes(), mimetypes.guess_type(name)[0] or "application/octet-stream")
                elif path.startswith("/results/"):
                    directory = (ROOT / "results").resolve()
                    file = (directory / path[len("/results/"):]).resolve()
                    if file.is_dir(): file = file / "index.html"
                    if directory not in file.parents or file.suffix not in (".html", ".json", ".jpg", ".png", ".svg", ".mp4") or not file.is_file():
                        self.send_json({"error": "找不到此结果"}, 404); return
                    if file.suffix == ".mp4":
                        self.send_video(file); return
                    self.send_bytes(file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream")
                elif path in ("/legacy/", "/legacy/index.html", "/app.js", "/scene.js", "/agent.css", "/original.html", "/legacy/app.js", "/legacy/scene.js", "/legacy/agent.css"):
                    filename = "index.html" if path in ("/legacy/", "/legacy/index.html") else path.rsplit("/", 1)[-1]
                    file = ROOT / "web" / filename
                    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
                    self.send_bytes(file.read_bytes(), content_type + "; charset=utf-8")
                else:
                    self.send_json({"error": "找不到此路径"}, 404)
            except ValidationError as error:
                self.send_json({"error": str(error)}, error.status)

        def send_video(self, file, content_type="video/mp4"):
            size = file.stat().st_size
            header = self.headers.get("Range")
            start, end = 0, size - 1
            if header:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
                if not match or not any(match.groups()):
                    self.send_json({"error": "无效的视频范围"}, 416); return
                left, right = match.groups()
                if left:
                    start = int(left); end = min(int(right), end) if right else end
                else:
                    start = max(0, size - int(right))
                if not 0 <= start <= end < size:
                    self.send_response(416); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers(); return
            self.send_response(206 if header else 200)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if header: self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with file.open("rb") as source:
                source.seek(start)
                self.wfile.write(source.read(end - start + 1))

        def do_POST(self):
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc != self.headers.get("Host"):
                self.send_json({"error": "请从同源页面调用本地 API"}, 403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if urlparse(self.path).path == "/api/emotion/analyze":
                    if not 0 < length <= MAX_UPLOAD_BYTES:
                        raise ValidationError("视频不能超过 20 MiB", 413)
                    if self.headers.get_content_type() != "multipart/form-data":
                        raise ValidationError("请使用 multipart/form-data 上传视频", 415)
                    body = self.rfile.read(length)
                    if len(body) != length:
                        raise ValidationError("视频上传不完整，请重试")
                    self.send_json(analyze_recording(body, self.headers.get("Content-Type", "")))
                    return
                limit = 12 * 1024 * 1024 if urlparse(self.path).path == "/v1/scene-references" else 65536
                if not 0 < length <= limit:
                    raise ValidationError("JSON 请求超过此接口的大小限制", 413)
                if self.headers.get_content_type() != "application/json":
                    raise ValidationError("请使用 application/json", 415)
                value = json.loads(self.rfile.read(length), parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
                routes = {"/api/agent/decide": agent.decide, "/api/agent/feedback": agent.feedback,
                          "/api/agent/preferences": agent.explicit_preference,
                          "/api/demo/analyze-video": analyze_video}
                if simulation:
                    routes.update({"/v1/sessions": simulation.create, "/v1/context": simulation.context,
                                   "/v1/music/actions": lambda x: simulation.music_call("action", x),
                                   "/v1/music/feedback": lambda x: simulation.music_call("feedback", x),
                                   "/v1/music/acks": lambda x: simulation.music_call("ack", x),
                                   "/api/demo/publish-video-results": lambda x: publish_video_results(x, simulation),
                                   "/v1/scene-references": simulation.scene_references,
                                   "/v1/perceptions": simulation.perceive, "/v1/retry-memory": simulation.retry_memory,
                                   "/v1/actions": lambda x: simulation.call("Action", x),
                                   "/v1/acks": lambda x: simulation.call("Ack", x),
                                   "/v1/feedback": lambda x: simulation.call("Feedback", x)})
                route = routes.get(urlparse(self.path).path)
                if route is None:
                    raise ValidationError("找不到此路径", 404)
                self.send_json(route(value))
            except ValidationError as error:
                self.send_json({"error": str(error)}, error.status)
            except (ValueError, UnicodeError, TypeError):
                self.send_json({"error": "请求 JSON 格式或字段类型无效"}, 400)
            except Exception:
                self.send_json({"error": "服务处理失败，本次事务已回滚"}, 500)
    return Handler


def main():
    load_env()
    config = Config()
    parser = argparse.ArgumentParser(description="Run the local Luma agent")
    parser.add_argument("--port", type=int, default=config.port)
    parser.add_argument("--db", help="Override database file (e.g. for a disposable demo)")
    args = parser.parse_args()
    if args.db:
        from pathlib import Path
        config.db = Path(args.db).resolve()
    store = Store(config.db)
    agent = Agent(store, config)
    simulation = Simulation(agent, config.db.with_name(config.db.stem + "-simulation.sqlite3"))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(agent, simulation))
    print("Luma ready at http://127.0.0.1:%d" % args.port, flush=True)
    print("Decision: %s | Retrieval: %s" % (config.vision_model if config.vision_enabled else "vision key required", "hybrid" if config.embedding_enabled else "bm25"), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        simulation.close()
        store.close()


if __name__ == "__main__":
    main()

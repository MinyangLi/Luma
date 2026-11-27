from contextlib import asynccontextmanager
import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from python_multipart import MultipartParser
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from .config import MAX_BYTES
from .contracts import AnalysisError, Result, request_uuid

logger = logging.getLogger("uvicorn.error")
ENDPOINT = "/api/v1/emotion/analyze"
BLOCK_SIZE = 64 * 1024
HEADER_LIMIT = 8192
TEXT_LIMIT = 256


class Upload:
    """Stream only the clip bytes to the request's temporary directory."""

    def __init__(self):
        self.request_id: str | None = None
        self.error: AnalysisError | None = None
        self.has_clip = self.too_large = self.complete = False
        self.size = 0

    @property
    def callbacks(self):
        return {name: getattr(self, name) for name in (
            "on_part_begin", "on_header_field", "on_header_value", "on_header_end",
            "on_headers_finished", "on_part_data", "on_part_end", "on_end",
        )}

    def on_part_begin(self):
        self.headers = {}
        self.header_name = bytearray()
        self.header_value = bytearray()
        self.header_size = 0
        self.field = b""
        self.value = bytearray()

    def _header(self, target, data, start, end):
        self.header_size += end - start
        if self.header_size > HEADER_LIMIT:
            raise AnalysisError("INVALID_REQUEST", "表单字段头过长")
        target.extend(data[start:end])

    def on_header_field(self, data, start, end):
        self._header(self.header_name, data, start, end)

    def on_header_value(self, data, start, end):
        self._header(self.header_value, data, start, end)

    def on_header_end(self):
        self.headers[bytes(self.header_name).lower()] = bytes(self.header_value)
        self.header_name.clear()
        self.header_value.clear()

    def on_headers_finished(self):
        mode, options = parse_options_header(self.headers.get(b"content-disposition", b""))
        if mode == b"form-data":
            self.field = options.get(b"name", b"")
        if self.field == b"clip":
            if b"filename" not in options or self.has_clip:
                self.error = AnalysisError("INVALID_REQUEST", "clip 必须是单个文件字段")
                self.field = b""
            else:
                self.has_clip = True
        if self.field == b"request_id" and (self.request_id is not None or b"filename" in options):
            self.error = AnalysisError("INVALID_REQUEST", "request_id 必须是单个 UUID 文本字段")
            self.field = b""

    def on_part_data(self, data, start, end):
        if self.field == b"clip":
            if self.size < MAX_BYTES:
                limit = min(end, start + MAX_BYTES - self.size)
                self.file.write(data[start:limit])
            self.size += end - start
            self.too_large = self.size > MAX_BYTES
        elif self.field == b"request_id" and len(self.value) <= TEXT_LIMIT:
            limit = min(end, start + TEXT_LIMIT + 1 - len(self.value))
            self.value.extend(data[start:limit])

    def on_part_end(self):
        if self.field == b"request_id":
            try:
                self.request_id = request_uuid(self.value.decode("ascii") if len(self.value) <= TEXT_LIMIT else "")
            except UnicodeError:
                self.error = AnalysisError("INVALID_REQUEST", "request_id 必须是 UUID")
            except AnalysisError as error:
                self.error = error

    def on_end(self):
        self.complete = True

    async def read(self, request: Request, path: Path):
        mode, options = parse_options_header(request.headers.get("content-type", ""))
        boundary = options.get(b"boundary", b"")
        if mode != b"multipart/form-data" or not 1 <= len(boundary) <= 70:
            raise AnalysisError("INVALID_REQUEST", "请求须使用 multipart/form-data")
        parser = MultipartParser(boundary, self.callbacks)
        with path.open("wb") as self.file:
            async for chunk in request.stream():
                for start in range(0, len(chunk), BLOCK_SIZE):
                    parser.write(chunk[start:start + BLOCK_SIZE])
            parser.finalize()
        if not self.complete:
            raise AnalysisError("INVALID_REQUEST", "multipart 表单未完整结束")
        if self.error:
            raise self.error
        if self.request_id is None:
            raise AnalysisError("INVALID_REQUEST", "缺少 request_id")
        if not self.has_clip:
            raise AnalysisError("INVALID_REQUEST", "缺少 clip")
        if self.too_large:
            raise AnalysisError("FILE_TOO_LARGE", "片段超过 20 MiB")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.analyzer = None
    try:
        from .core import Analyzer, Decoder

        app.state.analyzer = await run_in_threadpool(lambda: Analyzer(Decoder()))
        logger.info("CPU 模型就绪 face=ready voice=ready transcript=ready pose=ready")
    except AnalysisError as error:
        logger.error("模型未就绪 code=%s message=%s", error.code, error)
    except Exception as error:
        logger.error("模型初始化失败 error_type=%s message=%s", type(error).__name__, error)
    try:
        yield
    finally:
        if app.state.analyzer is not None:
            await run_in_threadpool(app.state.analyzer.close)


app = FastAPI(title="AIAA3800 Emotion API", version="1.0", lifespan=lifespan)
request_logger = logging.getLogger("emotion_module")
request_logger.setLevel(logging.INFO)
request_logger.addHandler(logging.StreamHandler())
request_logger.propagate = False


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, _error: RequestValidationError):
    problem = AnalysisError("INVALID_REQUEST", "请求字段无效")
    return JSONResponse(problem.payload(getattr(request.state, "request_id", None)), status_code=400)


@app.post(ENDPOINT, response_model=Result, openapi_extra={"requestBody": {
    "required": True,
    "content": {"multipart/form-data": {"schema": {
        "type": "object",
        "required": ["request_id", "clip"],
        "properties": {"request_id": {"type": "string", "format": "uuid"},
                       "clip": {"type": "string", "format": "binary"}},
    }}},
}})
async def analyze(request: Request):
    upload = Upload()
    try:
        with TemporaryDirectory(prefix="emotion-") as directory:
            path = Path(directory) / "clip"
            await upload.read(request, path)
            request.state.request_id = upload.request_id
            analyzer = request.app.state.analyzer
            if analyzer is None:
                raise AnalysisError("SERVICE_UNAVAILABLE", "本地模型未就绪，请检查服务启动日志")
            from .core import analyze_clip

            result = await run_in_threadpool(analyze_clip, path, upload.request_id, analyzer)
            return result.payload()
    except (MultipartParseError, ClientDisconnect):
        problem = AnalysisError("INVALID_REQUEST", "multipart 表单不可解析")
    except AnalysisError as error:
        problem = error
    except OSError as error:
        logger.error("request_id=%s error_type=%s", upload.request_id, type(error).__name__)
        problem = AnalysisError("SERVICE_UNAVAILABLE", "无法保存临时片段")
    if not hasattr(request.state, "request_id") or request.app.state.analyzer is None:
        logger.info("request_id=%s error=%s", upload.request_id, problem.code)
    return JSONResponse(problem.payload(upload.request_id), status_code=problem.status)

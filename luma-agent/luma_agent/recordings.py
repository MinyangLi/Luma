"""Validate a browser recording and relay its original bytes to local A."""
import json
from email import policy
from email.parser import BytesParser
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .schema import ValidationError, perception, require, uuid_value

MAX_CLIP_BYTES = 20 * 1024 * 1024
MAX_UPLOAD_BYTES = MAX_CLIP_BYTES + 65536


def analyze_recording(body, content_type):
    require(0 < len(body) <= MAX_UPLOAD_BYTES, "视频不能超过 20 MiB", 413)
    require(isinstance(content_type, str) and len(content_type) < 512
            and '\r' not in content_type and '\n' not in content_type, "视频上传格式无效", 415)
    message = BytesParser(policy=policy.default).parsebytes(
        ('Content-Type: ' + content_type + '\r\nMIME-Version: 1.0\r\n\r\n').encode() + body)
    require(message.get_content_type() == 'multipart/form-data' and message.is_multipart(),
            "请使用 multipart/form-data 上传视频", 415)
    fields = {}
    for part in message.iter_parts():
        name = part.get_param('name', header='content-disposition')
        require(name in ('request_id', 'clip') and name not in fields, "需要单个 request_id 和 clip")
        require(not part.is_multipart(), "视频字段格式无效")
        fields[name] = part
    require(set(fields) == {'request_id', 'clip'}, "缺少 request_id 或视频 clip")
    rid_bytes = fields['request_id'].get_payload(decode=True)
    require(isinstance(rid_bytes, bytes) and len(rid_bytes) <= 64, "request_id 无效")
    try:
        rid = uuid_value(rid_bytes.decode('ascii'))
    except UnicodeError:
        raise ValidationError("request_id 必须是 UUID") from None
    clip = fields['clip'].get_payload(decode=True)
    require(fields['clip'].get_filename() is not None and isinstance(clip, bytes) and len(clip) > 0, "视频为空")
    require(len(clip) <= MAX_CLIP_BYTES, "视频不能超过 20 MiB", 413)
    request = Request('http://127.0.0.1:8765/api/v1/emotion/analyze', data=body,
                      headers={'Content-Type': content_type})
    try:
        with urlopen(request, timeout=120) as response:
            result = perception(json.load(response))
    except HTTPError as error:
        try:
            problem = json.loads(error.read(65536)).get('error', {})
            detail = problem.get('message', '') if isinstance(problem, dict) else ''
        except (ValueError, UnicodeError):
            detail = ''
        raise ValidationError(detail or '视频分析失败，请换一段 2–10 秒的 MP4 或 WebM 视频',
                              error.code if error.code in (400, 413, 415, 422) else 502) from None
    except (TimeoutError, URLError, OSError):
        raise ValidationError('无法完成视频分析，请确认本机 A 服务（8765）已启动后重试', 502) from None
    except (ValueError, TypeError):
        raise ValidationError('A 服务返回了无效结果，请重试', 502) from None
    require(result['request_id'] == rid, '视频分析的请求编号不匹配，请重试', 502)
    return {'perception': result}

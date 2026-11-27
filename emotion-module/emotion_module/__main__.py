import argparse
from contextlib import redirect_stdout
import json
import logging
from pathlib import Path
import sys
from uuid import uuid4

from .contracts import AnalysisError, request_uuid


def main() -> int:
    parser = argparse.ArgumentParser(description="分析本地 MP4 或 WebM，向标准输出写入 API v1 JSON")
    parser.add_argument("clip", type=Path)
    parser.add_argument("--request-id", default=str(uuid4()), help="UUID，省略时自动生成")
    parser.add_argument("--verbose", action="store_true", help="向标准错误输出诊断信息")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("emotion_module").setLevel(logging.INFO)
    request_id = None
    try:
        request_id = request_uuid(args.request_id)
        with redirect_stdout(sys.stderr):
            from .core import analyze_clip

            result = analyze_clip(args.clip, request_id)
        print(json.dumps(result.payload(), ensure_ascii=False, allow_nan=False))
        return 0
    except AnalysisError as error:
        if args.verbose:
            logging.exception("诊断信息")
        print(json.dumps(error.payload(request_id), ensure_ascii=False))
    except ImportError as error:
        if args.verbose:
            logging.exception("诊断信息")
        problem = AnalysisError("SERVICE_UNAVAILABLE", f"项目依赖加载失败（{type(error).__name__}）")
        print(json.dumps(problem.payload(request_id), ensure_ascii=False))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

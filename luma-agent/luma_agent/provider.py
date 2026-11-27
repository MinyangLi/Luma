import json
import math
import urllib.error
import urllib.request


class ProviderError(Exception):
    pass


class Provider:
    def __init__(self, config):
        self.config = config

    def post(self, base, key, route, payload):
        request = urllib.request.Request(
            base + route, data=json.dumps(payload, allow_nan=False).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                raw = response.read(4 * 1024 * 1024 + 1)
            if len(raw) > 4 * 1024 * 1024:
                raise ProviderError("模型响应过大")
            return json.loads(raw)
        except urllib.error.HTTPError as error:
            # Provider response bodies may contain credentials or submitted personal data.
            raise ProviderError("模型服务 HTTP " + str(error.code)) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise ProviderError("模型服务暂不可用或响应格式无效") from None

    def chat(self, system, data, images=None):
        c = self.config
        visual = images is not None
        model = c.vision_model if visual else c.llm_model
        if "flash" in model.lower():
            raise ProviderError("本项目已禁用 Flash 型号，请配置 Max / Pro 型号")
        if visual and not c.vision_enabled:
            raise ProviderError("尚未配置视觉模型 VISION_BASE_URL / VISION_API_KEY")
        content = json.dumps(data, ensure_ascii=False)
        if visual:
            if not images:
                raise ProviderError("看图决策缺少实际场景图片")
            content = [{"type": "text", "text": content}]
            for item in images:
                content.extend([
                    {"type": "text", "text": json.dumps(item["metadata"], ensure_ascii=False)},
                    {"type": "image_url", "image_url": {"url": item["data_url"]}},
                ])
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": content}],
            "response_format": {"type": "json_object"},
            "max_tokens": 8192,
        }
        if model == "deepseek-v4-pro":
            payload.update(thinking={"type": "enabled"}, reasoning_effort="max")
        elif model == "qwen4-max":
            payload["enable_thinking"] = True
        result = self.post(c.vision_url if visual else c.llm_url,
                           c.vision_key if visual else c.llm_key, "/chat/completions", payload)
        try:
            answer = json.loads(result["choices"][0]["message"]["content"])
            if not isinstance(answer, dict):
                raise ValueError()
            return answer
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("模型未返回有效 JSON 对象") from None

    def embeddings(self, texts):
        c = self.config
        result = self.post(c.embedding_url, c.embedding_key, "/embeddings", {
            "model": c.embedding_model, "input": texts, "encoding_format": "float"})
        try:
            data = sorted(result["data"], key=lambda row: row["index"])
            if [row["index"] for row in data] != list(range(len(texts))):
                raise ValueError()
            vectors = [row["embedding"] for row in data]
            size = len(vectors[0])
            if not size or any(len(v) != size or not all(type(x) in (int, float) and math.isfinite(x) for x in v) for v in vectors):
                raise ValueError()
            return vectors
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("Embedding 响应格式无效") from None

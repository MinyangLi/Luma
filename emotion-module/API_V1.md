# 与队友的 API v1 约定（可原样转发）

**端点**：`POST http://127.0.0.1:8765/api/v1/emotion/analyze`。请求体为 `multipart/form-data`，响应为 JSON。接口按同机约定；分机时，127.0.0.1 指向调用者自己的电脑，联调双方另行配置服务地址。主界面推荐通过同源代理转发。

| 请求字段 | 类型 | 说明 |
|---|---|---|
| request_id | 必填 UUID 字符串 | 前端每段生成一个，用于对应响应 |
| clip | 必填二进制文件 | 已停止录制的完整 WebM 或 MP4，视频必需，音频可选 |

成功响应 HTTP 200。所有字段都存在。

```json
{
  "request_id": "67e550f7-c71b-48ab-8fee-dcb50be32527",
  "emotion": "sad",
  "status": "user_reported",
  "confidence": null,
  "activity_level": "low",
  "sources": ["transcript", "pose"]
}
```

| 响应字段 | 类型与约束 |
|---|---|
| request_id | 原样返回有效请求编号 |
| emotion | happy / neutral / sad / angry / fear / surprise / disgust，或 null |
| status | user_reported / estimated / uncertain |
| confidence | estimated 时为 0–1 的数值，其他情况为 null |
| activity_level | low / medium / high，或 null |
| sources | 去重数组，仅使用 face、voice、transcript、pose；全部缺失时为空数组 |

已成功处理的静音片段、遮挡片段和情绪冲突均可返回 200。下游仅在 status 为 user_reported 或 estimated 时采用 emotion。uncertain 或服务错误时，保持上次的反馈。neutral 是已识别的中性情绪。

错误格式为 `{"request_id":null,"error":{"code":"INVALID_REQUEST","message":"缺少 request_id"}}`。有有效 UUID 时回传它。采用 400 INVALID_REQUEST（字段缺失或 UUID 非法）、413 FILE_TOO_LARGE、415 UNSUPPORTED_FORMAT、422 INVALID_CLIP（不可解码、无视频轨或时长超限）、503 SERVICE_UNAVAILABLE（模型未就绪或推理不可用）。统一处理框架默认校验错误，确保队友收到同一种结构。

浏览器对接示意，clipBlob 是停止录制并合并后的完整 Blob。采集和反馈组件由主界面实现。

```javascript
const form = new FormData();
const id = crypto.randomUUID();
form.append("request_id", id);
const isMp4 = clipBlob.type.startsWith("video/mp4");
form.append("clip", clipBlob, isMp4 ? "clip.mp4" : "clip.webm");
const response = await fetch("/api/v1/emotion/analyze", { method: "POST", body: form });
const result = await response.json();
if (response.ok && result.request_id === id && result.status !== "uncertain") {
  applyFeedback(result.emotion, result.activity_level); // 由下游实现
}
```


# 模型配置（视觉决策版）

先把 `.env.example` 复制为 `.env`，填写自己的 API Key。文本总结模型配置为 `deepseek-v4-pro`（thinking enabled，reasoning_effort=max）。程序禁止调用名称含 Flash 的型号。

看图并生成环境参数使用 `qwen4-max`，开启 `enable_thinking=true`。请填入自己的百炼 Key；模板使用北京地域的共享接入地址：

```dotenv
VISION_MODEL=qwen4-max
VISION_API_KEY=在这里填写自己的Key
VISION_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
```

北京共享地址可跨业务空间使用，不需要另外填写Workspace ID。若以后换地域，Key与Base URL需一起修改。原开发环境已验证过九图调用；新安装需自行配置凭证。

- [千问多图输入与地域调用地址](https://help.aliyun.com/zh/model-studio/vision)
- [获取百炼API Key](https://help.aliyun.com/zh/model-studio/get-api-key)
- [DeepSeek模型能力：Pro仅支持文本](https://api-docs.deepseek.com/api/list-models/)

没有视觉凭证时，仍可运行仿真、采集9张参数参考图、手动调光、评分与更新记忆；自动环境决策会明确返回 `configuration_required`，不会改用Flash或旧规则生成假结果。

RAG 默认使用本地中文/英文 BM25、上下文匹配和SQLite个人记忆，无须另一个Key。可选语义检索仍使用 `EMBEDDING_BASE_URL / EMBEDDING_API_KEY / EMBEDDING_MODEL`，本次不需要填写。

DeepSeek负责把已确认的用户反馈补充为可读总结。调整幅度的数值统计由真实反馈计算；即使总结服务失败，实际反馈与数值记忆仍会保存。所有Key只在本机服务端 `.env` 中，前端和导出结果不包含Key。

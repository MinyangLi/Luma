# 千问真实调用验证（当前状态）

2026-11-24，用户提供百炼Key后，已使用北京Base URL完成真实qwen4-max多图调用。

- 五组模拟A输入分别使用无历史反馈的独立测试用户，每组实际发送当前场景及8张参数参考图。全部返回vision_llm，校验无警告，确认执行后均收到applied回执。
- 最终参数：happy 58% / 3400 K / #F0BE86；sad 52% / 3200 K / #E9B07A；angry 52% / 3400 K / #E7BE93；neutral 55% / 3300 K / #E8B87A；uncertain 58% / 3400 K / #F0B878。没有把这些演示执行记为用户喜好。
- 五组均在浏览器恢复保存的会话后，以相同全景视角截图；结果、逐组JSON与执行事件在results/qwen/。当前页面为http://127.0.0.1:8787/results/qwen/。
- 实际个人化验证：与happy相同输入、相同65% / 4000 K起点，隔离测试用户visual_calibration_test已有一次手动72% / 4000 K、评分5的反馈。千问返回72% / 4000 K / #EDC58C，引用原episode与preference，并明确说明样本仅一次、证据有限。真实执行已applied，见personalization.json与personalized.jpg。
- 检查发现sad的模型说明将52写成处于55与65之间，该文字不准确；原始回答保留，结果页与JSON的validation_notes中已标注。实际输出与执行亮度都是52。参数校验不等同于对模型自然语言说明的正确性保证。
- 服务已重启并恢复全部保存状态；浏览器验证结果画廊可打开。两种API Key只存在本地服务端.env，权限0600；公开web/results文件未包含任一Key。

以下为配置千问Key之前的历史验证记录，保留过程证据：

# 视觉决策版验证记录

2026-11-24，本次修改：

- 31项单元/协议测试通过。覆盖真实image_url请求结构、任意合法参数输出、非法输出保持灯光、用户隔离、过期图片拒绝、反馈原始起点/建议/最终值关联、重复请求、执行回执、评分、重启、不同分区的尺度隔离、未配置视觉Key时明确阻塞。涉及千问决策的自动测试使用明确标注的测试替身，不是真实千问调用。
- 浏览器运行实际Luma-v3，点击“生成环境建议”采集9张JPEG：当前图、基准图、3张亮度图、2张色温图、2张氛围色图。人工检查画面差异，采集后实际灯光未变。截图：`results/visual-references.jpg`。
- 用同一批实际采集图片验证Provider将9张base64图片与对应参数组装成9个image_url块。完整待发送请求：`results/visual-request-preview.json`，明确标记`transmitted:false`。本次未获得千问Key，未发送真实千问请求，不能据此声称模型选出的场景已验证。
- 隔离测试用户`visual_calibration_test`：浏览器将亮度65调到72，收到applied回执后给测试评分5，实际记录为before=65、final=72、net_change=+7。
- DeepSeek `deepseek-v4-pro`（thinking enabled、reasoning_effort=max）真实API调用成功。反馈总结准确记录手动从65调到72、无模型建议、样本仅一次。独立手动设定的user_correction为null，不虚构“对模型建议的修正”。
- 重启服务后再次采图并准备决策，9张图和上述反馈尺度同时进入模型输入，正向样本数1。证据：`results/visual-feedback-verification.json`。没有把模拟评分加入真实用户的偏好。
- 前端构建通过；公开web/results文件检查未包含DeepSeek Key；`.env`权限0600。原Downloads/Luma-v3未修改。

复现：`PYTHONPYCACHEPREFIX=/tmp/luma-pycache python3 -m unittest discover -s tests -v`。运行`./run.sh`，主页生成建议即可采图。配置千问凭证后才能验证实际视觉模型的五组输出及效果；此次未虚构新结果。

## 旧版存档

`results/01-happy`至`05-uncertain`及`memory-verification`来自此前文本候选决策版本，旧模型为deepseek-flash；不是本次视觉Agent的输出。结果页已显著标注，保留文件用于对照。本版运行代码禁用Flash。

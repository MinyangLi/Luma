# Luma：图片参考与反馈记忆 Agent

对接 A 的结构化输出和 Luma-v3 仿真。由视觉模型直接生成环境参数；同一用户的实际评分与手动修正是后续调整尺度的主要依据。没有模型参数训练。

## 运行

```sh
cd Luma/luma-agent
./run.sh
```

打开 http://127.0.0.1:8787/ 。Python运行时只用标准库。前端已构建；修改前端后运行 `npm run build --prefix web/v3`。

### 现场录制与自由表达

首页点击“开始录制”后申请前置摄像头和麦克风；约 3 秒后可点击“结束录制”，9 秒自动结束。停止后关闭设备，保留本页预览，支持重录。也可选择已有的 2–10 秒 MP4/WebM 片段，最大 20 MiB。

在“此刻的感受与想法”中自由表达，例如“有点烦，但说不上来想怎样”。点击“生成环境修改”后，页面上传视频给本机 A，再将真实识别输出、用户原话、九张当前场景参考图和个人记忆交给 Agent。用户无需选择固定目标；内部使用 `adaptive`。有效修改自动瞬切到场景并发送执行回执；需要澄清或保持时显示实际模型回复。上传或模型失败会保留本页视频和输入，供重试。评分记忆包含这次自由表达。

现场使用需要本机 A 服务（`../emotion-module/run-macos.sh`，8765）与 Luma（8787）同时运行。首次录制需在浏览器允许摄像头和麦克风；页面加载不会自行开启设备。

新增接口 `POST /api/emotion/analyze`：同源 `multipart/form-data`，字段 `request_id`（UUID）和 `clip`（MP4/WebM 文件）；返回 `{"perception": A的原始结构化输出}`。服务端将原始视频字节转发给本机 A，不永久保存录制视频。自由表达继续通过 `/v1/perceptions` 的 `instruction` 字段提交，并在会话的 `user_expression` 中保留。

### 自动配乐与音乐反馈

完整曲库包含九首；公开仓库附带三首平静类音频，其余按根目录 README 从原来源准备。生成环境时，同一次模型调用从实际存在的本地曲目中选音乐和音量。默认自动播放，无需额外确认；用户要求安静或关闭“以后自动配乐”时保持安静。音乐与灯光独立，灯光保持时也可换音乐。播放器支持暂停、继续、换一首、切换类别／曲目、0–100% 音量和“这次不听”。浏览器声音权限在用户点击页面时预先激活；确实被浏览器阻止时显示播放按钮重试。

音乐的喜欢／不喜欢、音量修正、主动选曲和文字感受单独写入 `music_episode`；持续自动配乐设置写入 `music_preference`。下次通过 BM25 检索同一用户的音乐经历，连同曲目标签、当前播放状态一起送入模型的 `music_context`。音乐反馈不写入灯光偏好。播放成功、自然结束和技术故障不作为喜好；单次跳过／停止不推断永久厌恶。同一次音乐体验的重复评分更新原记录。

`GET /api/music/catalog` 返回可用曲库；`GET /api/music/audio/<track_id>` 返回带正确音频 MIME 与 Range 支持的本地文件。`POST /v1/music/actions`、`/v1/music/acks`、`/v1/music/feedback` 分别处理操作、实际播放状态和明确反馈；使用 `request_id` 去重，`expected_revision` 防止陈旧操作，反馈关联当前 `command_id`。每条命令只执行一次，状态轮询不重播音频。源文件和使用条件见 `data/music-library/README.md`；梦幻曲使用已验证的 M4A 播放版，四首官方试听显示为 30 秒片段并自然结束。

录制时暂停音乐、声音随调光前后对比切换等现场联动留待后续接入。

### 真实视频瞬切演示

打开 http://127.0.0.1:8787/results/video-demo/ 。三段 RAVDESS 原始视频分别经过本机 A 与千问九图决策，页面重放已验证的结果。一键直接切换 Reference / Result，无灯光渐变；远景和近景都能切换，换镜头保持当前灯光。原来的模拟输入演示仍在 `results/demo-three/`。

要重新生成，先启动 `../emotion-module/run-macos.sh`，再点击页面的“重新运行视频分析”。采集页依次调用 A、采集九张参考图、调用 Agent、实际渲染并回执，全部完成后自动保存三组结果，并提供返回演示页的链接。录屏时直接使用已保存的结果，不需要等待模型。演示不会自动提交偏好评分。

看图决策配置为千问 `qwen4-max`；DeepSeek `deepseek-v4-pro`负责文本反馈总结。公开仓库不含 API Key，请在本机 `.env` 中填写；千问配置模板使用北京共享 Base URL，见 [CONFIGURATION.md](CONFIGURATION.md)。已完成实际九图调用与五组仿真输出。移除视觉配置时界面会明确提示，当前灯光保持。

## 每次决策的输入

1. A的原始JSON：`request_id / emotion / status / confidence / activity_level / sources`。不把confidence当情绪强度，不把activity_level当arousal。
2. 当前目标、房间、时段、用户补充要求、当前灯光。
3. 当前Three.js场景的9张实际渲染图：当前、基准、亮度10/55/100、色温2200/6500、暖/冷氛围色。每张图都附准确参数，保持相同相机、材质与分区强度。图片以 `image_url` + base64实际发送，不是只发送文件名或文字描述。
4. 参数范围、单位和真实渲染含义。参考图是标尺，不是候选列表。
5. RAG检索结果、明确个人约束、最近30次同一目标/房间/时段的实际反馈及尺度统计。

完整system prompt保存在 [environment.txt](luma_agent/prompts/environment.txt)。模型请求的文字输入、图片ID、system prompt哈希、实际输出及引用依据保存在decision的`audit / model_output`中。模型返回简短的可检查依据 `reason / scale_basis`；系统不生成或假称保存了未返回的思维过程。

## 输出给仿真

```json
{
  "decision": "propose",
  "target": {"brightness": 72, "temperature": 3500, "color": "#E8B58A"},
  "duration": 4,
  "engine": "vision_llm",
  "model": "qwen4-max",
  "reason": "模型生成的建议说明",
  "scale_basis": "模型引用个人实际反馈的幅度依据",
  "memory_ids": [],
  "visual_reference_ids": ["current", "brightness-55", "baseline"]
}
```

以上只是接口格式示例，不是真实模型生成结果。亮度10–100整数；色温2200–6500 K、100 K步长；氛围色为合法`#RRGGBB`。模型可以自由选择范围内数值，不再选择candidate_id，也没有固定的情绪→目标或固定delta映射。

用户确认后执行4秒灯光过渡。只有通过参数检查的结果才进入执行协议；模型调用失败或连续两次输出无效时保持灯光，绝不暗中退回固定调光规则。`hold / ask`的target为null。

## 反馈如何改变后续尺度

评分关联实际已执行的command。若用户修改了模型建议，记录原起点、原建议、最终选择、评分和渲染上下文。没有建议的独立手动调整也可评分。

例如原亮度65、模型建议45、用户最终调回62且给5分，记忆保存：净变化-3，用户相对建议修正+17。后续决策能看到此记录，而不是只知道“喜欢62”。多次反馈汇总最终值、净变化、修正量的min/median/max；同一房间但不同分区灯光的记录不会混进同一尺度统计。这个分布是证据，不是硬性限制。

4–5分为正向证据；1–2分为负向证据；3分是中性，不进入正向尺度统计。旧API中的明确“保留体验”也可作为选择证据；执行成功、仅确认预览、沉默或模型输出不建立喜好。整体方案被拒绝不会被拆成“用户讨厌每个参数”。一次反馈只记为有限证据，多次一致反馈升级为重复证据；矛盾记录仍保留给模型判断。

记忆与场景图持久化在 `data/`，按user_id隔离。重启后保留。默认BM25检索，可选Embedding；数值记忆更新不依赖训练或向量服务。

## 对接与验证

见 [V3_INTEGRATION.md](V3_INTEGRATION.md) 的采图→决策→确认→回执→评分接口。

```sh
PYTHONPYCACHEPREFIX=/tmp/luma-pycache python3 -m unittest discover -s tests -v
```

[VERIFICATION.md](VERIFICATION.md) 区分协议替身测试、实际浏览器采图、真实模型验证。`results/qwen/`为本次真实千问九图决策的5组结果与截图。`results/`根目录原来的5组场景是旧版文本候选决策存档，页面已标注。旧`/legacy/`调试页不具备采图流程，使用当前主页。

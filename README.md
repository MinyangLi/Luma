# Luma · 栖光

把短视频里的情绪线索、用户自由表达和个人反馈，转成虚拟房间的灯光与音乐。用户不必先选一个目标，可以直接说“有点烦，但不知道想怎样”。

包含前端仿真、Agent、RAG／反馈记忆、A 情绪识别源码和现有演示。模型权重、API Key、个人数据库及已安装的依赖不在仓库内。

![Luma 场景](luma-agent/results/video-demo/verification/far-result.jpg)

## 下载后先看效果

需要 Python 3.10+，前端已构建，直接运行不需要 Node.js：

```sh
git clone https://github.com/MinyangLi/Luma.git
cd Luma/luma-agent
python3 -B -m luma_agent.server
```

打开 <http://127.0.0.1:8787/>。未配置 API Key 时可以查看场景、手动调光和播放仓库内的音乐；自动生成会提示需要配置模型。

已保存的三种情绪演示：<http://127.0.0.1:8787/results/video-demo/>；成片：<http://127.0.0.1:8787/results/video-demo/film/>。这些页面可查看既有结果，不需要重新调用模型。

新版英文 demo 的制作脚本在 `luma-agent/examples/`。本地成片路径为 `luma-agent/results/complete-demo-en/Luma-demo-English.mp4`。复现剪辑需要本地的三段视频、场景渲染和反馈记录。含官方试听配乐的成片仅保存在本机。

## 跑完整流程

### 1. 配置 Agent

在 `luma-agent/` 内：

```sh
cp .env.example .env
```

填写 `VISION_API_KEY`（千问场景决策）和 `LLM_API_KEY`（DeepSeek 文本反馈总结）。模型名称及 Base URL 在模板中，需与自己的账户开通范围对应。RAG 默认使用本地 BM25，不需要 Embedding Key。配置后重启服务。详见 [配置说明](luma-agent/CONFIGURATION.md)。

### 2. 安装并启动 A

在另一个终端进入 `emotion-module/`。用 Conda 创建 Python 3.10 和 FFmpeg 9.1 环境：

```sh
conda create -y -n luma-emotion -c conda-forge python=3.10 ffmpeg=9.1 pip
conda activate luma-emotion
```

macOS 安装 PyTorch：

```sh
python -m pip install torch==2.7.1 torchaudio==2.7.1
```

Linux／Windows CPU 环境使用：

```sh
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1 torchaudio==2.7.1
```

继续在 `emotion-module/` 内执行：

```sh
python -m pip install -r requirements.txt
python -m pip check
python -m emotion_module.prepare_models
python -m uvicorn emotion_module.api:app --host 127.0.0.1 --port 8765 --workers 1 --no-access-log
```

权重约 1.9 GiB，从原始来源下载并校验；下载脚本需要 `curl`。已有权重可设置 `EMOTION_MODELS_DIR` 指向模型目录，跳过下载。历史验证平台为 macOS Apple Silicon 和 Ubuntu CPU；其他平台需自行验证依赖。接口见 [API_V1.md](emotion-module/API_V1.md)。

### 3. 录制、生成和反馈

保持 A（8765）与 Luma（8787）同时运行。在网页点击开始录制，结束后输入感受，再点击生成环境修改。系统提交视频给 A，采集九张场景标尺图，结合个人记忆调用视觉模型，应用灯光并默认播放音乐。音乐与灯光可以分别评分；反馈保存在使用者电脑，后续通过检索影响决策，不更新模型参数。

### 4. 补齐本地曲库

仓库附带五首完整录音（三首平静类、两首欢快类），以及全部九首的曲目清单、来源和署名。四段 Apple 官方试听可按需下载到本机。要在自己的电脑恢复原有曲库，请先阅读 [音乐来源与使用条件](luma-agent/data/music-library/README.md)，在仓库根目录运行：

```sh
python3 scripts/music_assets.py --list
python3 scripts/music_assets.py --download-missing
```

下载脚本从曲目原始来源获取缺失文件并核对 SHA-256，成功后重启 Luma。下载文件仍受各自使用条件约束，不会被 Git 跟踪；来源失效时可使用清单中的来源页面。没有补齐音频时，Agent 只会看到实际存在的曲目。

## 目录

| 目录 | 内容 |
|---|---|
| `luma-agent/web/v3/` | Three.js 场景、录制入口、音乐播放器与反馈界面 |
| `luma-agent/luma_agent/` | 决策、场景参数校验、RAG、个人记忆、HTTP 服务 |
| `emotion-module/` | A 的源码、依赖、模型下载与短视频 API |
| `luma-agent/results/` | 已有演示、公开测试输入与生成结果 |
| `luma-agent/data/music-library/` | 曲库清单、可随仓库分发的音频与署名 |

## 开发与测试

```sh
cd luma-agent
python3 -B -m unittest discover -s tests -v
node --test web/v3/music.test.js web/v3/recorder.test.js
```

修改前端后，在 `luma-agent/web/v3/` 执行 `npm ci` 和 `npm run build`。第三方素材遵循各自许可，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。公开仓库提供源码与素材，不等于已经部署为在线服务；完整应用需要 Python 后端，不能仅用 GitHub Pages 托管。

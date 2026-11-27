# macOS 本地运行

原开发环境已在 Apple M3 / macOS arm64、Python 3.10、PyTorch 2.7.1、FFmpeg 9.1 上完成 CPU 推理验证。仓库不包含已安装的 Python 环境、FFmpeg 二进制或权重。

在 `emotion-module/` 内重建环境：

```sh
conda create -y -n luma-emotion -c conda-forge python=3.10 ffmpeg=9.1 pip
conda activate luma-emotion
python -m pip install torch==2.7.1 torchaudio==2.7.1
python -m pip install -r requirements.txt
python -m pip check
python -m emotion_module.prepare_models
./run-macos.sh
```

已有同版本权重时可设置 `EMOTION_MODELS_DIR`，跳过模型下载。启动脚本优先使用项目内已有 `.venv/` 和 `.ffmpeg/`，否则使用已激活环境的 Python、FFmpeg 和 FFprobe。

出现 `face=ready voice=ready transcript=ready pose=ready` 后打开 <http://127.0.0.1:8765/docs>。视频要求为 2–10 秒、MP4/WebM、最大 20 MiB，视频轨必需、音轨可选。输入输出见 [API_V1.md](API_V1.md)。已有进程占用 8765 时不要重复启动。

FFmpeg 8.0 在原开发环境的一段 WebM/Opus 输入上出现文件结束解析报错，9.1 已通过同一片段；安装命令沿用该版本。[上游修复](https://github.com/FFmpeg/FFmpeg/commit/618fc15e65f57c9ce25d4562f4b516129815608c)。

Luma 完整运行及曲库准备步骤见 [根目录 README](../README.md)。

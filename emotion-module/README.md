# AIAA3800 情绪感知模块

本模块接受一个人录制完成的短视频，返回面部、声线和语音内容综合得到的情绪，以及独立的上半身动作强度。支持 MP4 和 WebM，时长 2–10 秒，文件最大 20 MiB，必须有视频轨，音轨可选。输入输出协议见 [API_V1.md](API_V1.md)。

## 1. 安装并下载模型

已验证平台为 Ubuntu 22.04 x86_64，使用 CPU。解压后在包含此 README 的目录执行。需要可用的 Conda、`curl`，以及首次安装和下载时的网络。模型约 2.1 GB，全部安装完成后可在本地推理。

```bash
source "$(conda info --base)/etc/profile.d/conda.sh"
conda create -y --prefix "$PWD/.conda" --override-channels -c conda-forge python=3.10 ffmpeg=9.1 pip
conda env config vars set --prefix "$PWD/.conda" PYTHONNOUSERSITE=1 PYTHONPATH=
conda activate "$PWD/.conda"
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.7.1 torchaudio==2.7.1
python -m pip install -r requirements.txt
python -m pip check
python -m emotion_module.prepare_models
```

下载中断时重新运行准备命令即可。默认用项目内的 `models/`。已有同版本权重时，可以在启动前用 `EMOTION_MODELS_DIR` 指向权重目录。每次打开新终端后，在解压目录运行 `conda activate "$PWD/.conda"`。

## 2. 启动 API

```bash
python -m uvicorn emotion_module.api:app --host 127.0.0.1 --port 8765 --workers 1 --no-access-log
```

等终端显示四路模型均为 `ready`。API 在启动时把模型加载到内存，后续请求复用同一进程。收到 503 时，先看服务终端的启动日志，检查 Conda 环境和模型目录，再重启服务。

## 3. 本地验证

另开一个终端，在解压目录激活环境。下列命令生成 4 秒静音黑屏，并同时验证 CLI 和 HTTP。通过时 HTTP 为 200，两个入口均返回 `status=uncertain`、`emotion=null`、`sources=[]`。

```bash
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$PWD/.conda"
SMOKE_DIR="$(mktemp -d)"
CLIP="$SMOKE_DIR/clip.mp4"
ffmpeg -hide_banner -loglevel error \
  -f lavfi -i 'color=c=black:s=320x240:r=25' \
  -f lavfi -i 'anullsrc=r=16000:cl=mono' \
  -t 4 -c:v libx264 -pix_fmt yuv420p -c:a aac "$CLIP"
REQUEST_ID="$(python -c 'from uuid import uuid4; print(uuid4())')"
python -m emotion_module "$CLIP" --request-id "$REQUEST_ID"
curl --fail-with-body -sS \
  -F "request_id=$REQUEST_ID" \
  -F "clip=@$CLIP" \
  http://127.0.0.1:8765/api/v1/emotion/analyze
```

可用自己的 2–10 秒视频替换 `CLIP`。要测四路，录制时让一人的脸、双肩、肘和手腕入镜，并说一句清晰的当前状态，例如「我现在很开心」。

## 4. 接入整合工程

- 在主界面停止录制后，将完整 Blob 和一次录制对应的 UUID 分别作为 `clip`、`request_id` 加入 `FormData`，提交到 `POST /api/v1/emotion/analyze`。浏览器会自动设置 multipart 边界。
- 主界面与情绪服务同机时，让主界面的同源代理将该路径转发到 `http://127.0.0.1:8765`，保留路径、表单请求体和 HTTP 状态码。代理上传上限需为表单头和 20 MiB 的视频留出空间。分机时，由代理连接实际部署地址。
- 对照请求 UUID 处理返回。收到 `user_reported` 或 `estimated` 时，下游采用 `emotion`。收到 `uncertain` 或服务错误时保持上次反馈。可将 `activity_level` 单独用于控制反馈强度。
- 如需 Python 侧离线调用，核心入口为 `emotion_module.core.analyze_clip(path, request_id)`，返回对象的 `.payload()` 与 HTTP 成功字段一致。整合多个模块时可直接复用上述 HTTP 接口。

## 模型来源

- 面部使用 OpenCV YuNet 和 HSEmotion 的 `enet_b0_8_best_vgaf`。[OpenCV YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) · [HSEmotion ONNX](https://github.com/av-savchenko/hsemotion-onnx)
- 声线使用 emotion2vec+ base，转写使用 SenseVoiceSmall，动作使用 MediaPipe Pose Landmarker Lite。[emotion2vec+ base](https://huggingface.co/emotion2vec/emotion2vec_plus_base) · [SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall) · [Pose Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker/python)

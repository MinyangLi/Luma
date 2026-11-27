# Luma-v3 视觉决策接入

Downloads/Luma-v3 原目录未修改；工作副本在 `web/v3/`。沿用Three.js场景、材质和灯光，加入同一场景的参考图采集；渲染公式未变。

## 调用顺序

1. `POST /v1/sessions`：`user_id`和`context:{goal,room,time_period}`创建会话。
2. `GET /api/scene-reference-lights`：取得8个参考灯光参数；前端`room.captureReferences()`生成它们与当前场景共9张图片。只临时改变渲染值，结束后恢复当前视觉状态，不触发执行或记忆更新。
3. `POST /v1/scene-references`：`session_id,expected_revision,render_context,frames`。每个frame为`{id,light,data_url}`；data_url是JPEG/PNG base64。后端验证当前参数、参考取值、房间、图片类型与大小，返回bundle的`id`。只接受当前会话的图片；灯光变化后重新采集。
4. `POST /v1/perceptions`：`request_id,session_id,perception,instruction,scene_reference_id`。立即返回processing；后台把A的JSON、9张图片、参数语义和个人反馈送到视觉模型。`GET /v1/state?session_id=...`轮询结果。
5. 原v3执行协议：`POST /v1/actions`的confirm生成command；前端执行灯光过渡，再`POST /v1/acks`报告实际灯光。manual操作同样回执。参数只包含brightness/temperature/color。
6. `POST /v1/feedback`：`request_id,session_id,command_id,rating`，评分必须引用已applied的command。后台保存episode、更新数值尺度和个人偏好，再调用DeepSeek Pro补充总结；状态见`memory_jobs`。

`Action`的manual/confirm可额外携带`render_context`（renderer/room/zones/camera/exposure）。包装层保存它，原v3执行协议接收原有字段。这样不同分区强度下的评价不会混进同一个数值分布。

`/v1/context`更新目标、房间、时段；`/v1/retry-memory`重试中断任务。`/api/agent/memories?user_id=...`读取个人记忆，`/v1/export?session_id=...`导出全过程（不包含Key）。图片持久化在`data/scene-images/`，API通过只读的`/api/scene-images/<hash>.jpg`提供。

## 正向记忆与修正

模型建议发布后保留该次试用的before和proposed。连续manual调整直到评分前仍关联此试用；最终评分使用该command真正执行的final。试用结束、新感知请求或context变更会重置此关联。不会将执行回执当作喜欢。

`feedback_scale`在每次请求中重新计算，即使某条反馈没进入RAG top K，最近同场景的30次反馈仍会进入尺度输入。统计是实际观测值，不是固定步长或训练权重。

## 当前验证状态

千问Key已配置，使用北京共享Base URL。实际qwen4-max调用已接收9张渲染图，五组模拟输入均成功生成并执行环境参数，结果在results/qwen/。此前configuration_required的记录属于配置Key前的验证存档。

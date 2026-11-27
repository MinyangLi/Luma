"""Assemble the three actual Luma renders into a standalone comparison figure."""
import base64
import html
import json
import shutil
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BASE = {"brightness": 65, "temperature": 4000, "color": "#EDC58C"}
cases = json.loads((HERE / "cases.json").read_text())
db = sqlite3.connect(f"file:{ROOT / 'data/luma-simulation.sqlite3'}?mode=ro", uri=True)
sessions = [(sid, json.loads(s), json.loads(m)) for sid, s, m in db.execute("SELECT * FROM sessions")]
records = []
reference_bytes = None
render_context = None
for case in cases:
    matches = [(sid, s, m) for sid, s, m in sessions if m["user_id"] == case["user_id"] and m.get("result")]
    sid, state, meta = matches[-1]
    decision = meta["result"]
    before = decision["audit"]["model_input"]["scene_references"]
    after = meta["scene_references"]
    ref = next(f for f in before["frames"] if f["id"] == "current")
    final = next(f for f in after["frames"] if f["id"] == "current")
    assert decision["model"] == "qwen4-max" and decision["engine"] == "vision_llm"
    assert decision["audit"]["image_count"] == 9 and decision["decision"] == "propose"
    assert state["command"]["status"] == "applied"
    assert final["light"] == state["actual_light"] == decision["target"] == state["command"]["target"]
    assert ref["light"] == BASE and not meta["rated"]
    assert before["render_context"] == after["render_context"]
    raw = (ROOT / "data/scene-images" / ref["filename"]).read_bytes()
    if reference_bytes is None:
        reference_bytes, render_context = raw, before["render_context"]
        (HERE / "reference.jpg").write_bytes(raw)
    assert raw == reference_bytes, "All three reference images must be byte-identical"
    assert before["render_context"] == render_context
    shutil.copyfile(ROOT / "data/scene-images" / final["filename"], HERE / f"{case['id']}.jpg")
    records.append({"case": case, "session_id": sid, "reference": ref,
                    "result_image": final, "render_context": render_context,
                    "applied_command": state["command"], "decision": decision})

(HERE / "results.json").write_text(json.dumps({
    "description": "Three simulated emotions with explicit user goals; real Qwen decisions and unmodified Luma renderer images.",
    "reference": BASE, "all_reference_images_byte_identical": True,
    "feedback_submitted": False, "cases": records,
}, ensure_ascii=False, indent=2))

W, H = 2400, 2672
parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
         '<title>Luma — 三种情绪与目标，相同 Reference 下的场景对比</title>',
         '<desc>左列是完全相同的初始化场景，右列是 qwen4-max 根据模拟情绪、用户目标和九张参考图生成参数后，由原始 Luma 场景渲染得到的结果。</desc>',
         '<style>text{font-family:"PingFang SC","Noto Sans SC",Arial,sans-serif;fill:#1b3031}.muted{fill:#61716f}.label{font-family:Arial,sans-serif;font-weight:700;letter-spacing:3px}</style>',
         f'<rect width="{W}" height="{H}" fill="#f7f7f2"/>']

def text(x, y, value, size=30, **attrs):
    attr = ' '.join(f'{k.replace("_", "-")}="{html.escape(str(v), quote=True)}"' for k, v in attrs.items())
    parts.append(f'<text x="{x}" y="{y}" font-size="{size}" {attr}>{html.escape(value)}</text>')

def rect(x, y, w, h, fill, radius=0):
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"/>')

def image(x, y, path, name):
    data = base64.b64encode(path.read_bytes()).decode()
    parts.append(f'<clipPath id="{name}"><rect x="{x}" y="{y}" width="1080" height="675" rx="18"/></clipPath>')
    parts.append(f'<image x="{x}" y="{y}" width="1080" height="675" href="data:image/jpeg;base64,{data}" clip-path="url(#{name})"/>')

text(80, 68, 'LUMA / EMOTION → ENVIRONMENT', 24, **{"class": "label"})
text(80, 145, '三种情绪与目标，三种空间回应', 58, font_weight=650)
text(80, 198, '相同房间 · 相同镜头 · 相同初始化参数', 29, **{"class": "muted"})
text(2320, 193, 'REFERENCE   →   RESULTING IMAGE', 25, text_anchor="end", **{"class": "label"})

labels = [
    ('兴奋雀跃', '想庆祝，延续兴奋', '明亮暖橙 · 热烈、有活力', '#b76131'),
    ('疲惫低落', '想提振精神，继续阅读', '明亮冷白 · 清爽、清晰', '#376e8e'),
    ('紧张不安', '想降低刺激，安静放松', '低亮暖光 · 柔和、安静', '#836744'),
]
for i, (record, label) in enumerate(zip(records, labels)):
    y = 248 + i * 780
    name, goal, mood, accent = label
    rect(80, y, 8, 47, accent, 4)
    text(110, y + 35, f'0{i + 1}  {name}', 36, font_weight=650)
    text(450, y + 35, '用户目标：' + goal, 30, **{"class": "muted"})
    text(2320, y + 35, mood, 30, text_anchor="end", fill=accent)
    image(80, y + 60, HERE / 'reference.jpg', f'reference-{i}')
    image(1240, y + 60, HERE / f"{record['case']['id']}.jpg", f'result-{i}')
    target = record['decision']['target']
    text(80, y + 773, 'REFERENCE', 24, **{"class": "label"})
    text(305, y + 773, '亮度 65%   ·   色温 4000 K   ·   #EDC58C', 27, **{"class": "muted"})
    text(1240, y + 773, 'RESULT', 24, **{"class": "label"})
    text(1400, y + 773, f"亮度 {target['brightness']}%   ·   色温 {target['temperature']} K   ·   {target['color']}", 27)
    rect(2284, y + 748, 36, 28, target['color'], 5)

rect(80, 2608, 2240, 2, '#d5ddd7')
text(80, 2650, '模拟情绪 + 明确用户目标  /  qwen4-max 真实决策  /  原始 Luma 场景渲染', 26, **{"class": "muted"})
text(2320, 2650, '三组共用同一 Reference', 26, text_anchor="end", **{"class": "muted"})
parts.append('</svg>')
(HERE / 'comparison.svg').write_text('\n'.join(parts))
print(json.dumps({r['case']['id']:r['decision']['target'] for r in records},ensure_ascii=False))
print('Verified: three applied decisions, nine image inputs each, identical references and camera, zero ratings.')

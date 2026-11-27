"""Publish verified video-driven sessions for instant comparison playback."""
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/video-demo"
cases = json.loads((OUT / "cases.json").read_text())
db = sqlite3.connect("file:" + str(ROOT / "data/luma-simulation.sqlite3") + "?mode=ro", uri=True)
sessions = [(sid, json.loads(s), json.loads(m)) for sid, s, m in db.execute("SELECT * FROM sessions ORDER BY rowid")]
base = {"brightness": 65, "temperature": 4000, "color": "#EDC58C"}
records = []
for case in cases:
    candidates = [row for row in sessions if row[2]["user_id"] == case["user_id"]]
    assert candidates, "Session missing: " + case["id"]
    sid, state, meta = candidates[-1]
    result = meta.get("result") or {}
    assert meta["analysis"]["status"] == "ready", "Analysis incomplete: " + case["id"]
    assert result.get("engine") == "vision_llm" and result.get("model") == "qwen4-max"
    assert result["audit"]["image_count"] == 9
    assert result["audit"]["model_input"]["context"]["perception"] == meta["perception"]
    if result["decision"] == "propose":
        assert state["command"]["status"] == "applied"
        assert state["actual_light"] == result["target"] == state["command"]["target"]
    else:
        assert state["actual_light"] == base
    assert not meta["rated"] and not meta["memory_jobs"], "Demo must not create preference feedback"
    case = {**case, "perception": meta["perception"]}
    records.append({"case": case, "session_id": sid, "reference": base,
                    "actual_light": state["actual_light"], "applied_command": state["command"],
                    "render_context": meta["render_context"], "decision": result,
                    "playback_transition_ms": 0})
manifest = {"description": "Original RAVDESS video -> local A -> Qwen with nine rendered reference images -> verified scene.",
            "reference": base, "feedback_submitted": False, "playback_transition_ms": 0,
            "views": ["overview", "immersive"], "cases": records}
(OUT / "results.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
print(json.dumps([{"case": r["case"]["id"], "emotion": r["case"]["perception"]["emotion"],
                   "target": r["actual_light"], "session_id": r["session_id"]} for r in records], ensure_ascii=False, indent=2))

"""Run labelled demonstration feedback in a disposable, isolated memory store."""
import base64
import copy
import json
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from luma_agent.agent import Agent
from luma_agent.config import Config, load_env
from luma_agent.music import initial_music, model_music_data
from luma_agent.storage import Store, encode

OUT = ROOT / "results/complete-demo"
FEEDBACK = "刚才的暖光太暗、太闷了。我想亮一点、冷一点，不想被安抚，想用重金属把这股火发泄出去。"
FINAL = {"brightness": 80, "temperature": 5500, "color": "#6F9DFF"}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    source = json.loads((ROOT / "results/candid-demo/results.json").read_text())
    original = next(c for c in source["cases"] if c["case"]["id"] == "angry")
    baseline = model_music_data(copy.deepcopy(original["agent_result"]))
    load_env()
    primary = Config().db
    with tempfile.TemporaryDirectory(prefix="luma-film-") as temp:
        config = Config()
        config.db = Path(temp) / "isolated-demo.sqlite3"
        assert config.db != primary
        store = Store(config.db)
        agent = Agent(store, config)
        user = "scripted_film_demo_angry"
        request = copy.deepcopy(baseline["audit"]["model_input"]["context"])
        request["user_id"] = user
        with store.transaction():
            store.db.execute("INSERT INTO decisions VALUES (?,?,?,?,?,?)", (
                baseline["decision_id"], user, request["request_id"], encode(request), encode(baseline), "proposed"))
        agent.feedback({"user_id": user, "decision_id": baseline["decision_id"],
                        "event_id": str(uuid4()), "action": "accepted"})
        print("Recording explicitly labelled demonstration feedback...", flush=True)
        saved = agent.feedback({"user_id": user, "decision_id": baseline["decision_id"],
                                "event_id": str(uuid4()), "action": "retained", "final_light": FINAL,
                                "rating": 5, "comment": "[演示反馈] " + FEEDBACK + " 手动调亮、调冷后的效果更合适，我保留现在这样。"})
        snapshot = {"scope": baseline["scope"], "emotion": "angry", "user_expression": request["instruction"],
                    "session_id": "film-demo", "command_id": "demo-first-track", "played": True,
                    "track_id": "calm-gymnopedie-1", "category": "calm", "proposed_music": baseline["music"]}
        rejected = agent.music.remember(user, snapshot, "dislike", "[演示反馈] 不想听安抚型钢琴，我想用重金属发泄一下。")
        snapshot.update(track_id="angry-thunder-god-preview", category="angry", command_id="demo-chosen-track")
        selected = agent.music.remember(user, snapshot, "select", "[演示操作] 选择 Thunder God。")
        liked = agent.music.remember(user, snapshot, "like", "[演示反馈] 这首 Thunder God 的重型音乐更合适，下次类似时也想听这一首。")
        original_bundle = baseline["audit"]["model_input"]["scene_references"]
        frames = []
        for frame in original_bundle["frames"]:
            p = ROOT / "data/scene-images" / frame["filename"]
            mime = "image/jpeg" if p.suffix == ".jpg" else "image/png"
            frames.append({"id": frame["id"], "light": frame["light"],
                           "data_url": "data:" + mime + ";base64," + base64.b64encode(p.read_bytes()).decode()})
        bundle = agent.scenes.save(user, "film-repeat", source["reference"], "living",
                                   {"render_context": original_bundle["render_context"], "frames": frames})
        print("Generating from the SAME video analysis, expression and Reference, with retrieved demo feedback...", flush=True)
        result = agent.decide({"request_id": str(uuid4()), "user_id": user, "perception": original["perception"],
                               "goal": "adaptive", "instruction": original["case"]["expression"],
                               "scene_reference_id": bundle["id"],
                               "context": {"room": "living", "time_period": "evening",
                                           "current_light": source["reference"], "current_music": initial_music()}})
        assert result["engine"] == "vision_llm", result.get("warnings")
        assert result["decision"] == "propose", result["reason"]
        assert result["feedback_scale"]["sample_count"] == 1
        assert saved["episode_id"] in {d["id"] for d in result["retrieved"]}
        assert rejected in {d["id"] for d in result["audit"]["model_input"]["music_context"]["memories"]}
        report = {"feedback_is_scripted_demonstration": True,
                  "formal_user_memory_modified": False, "feedback_text": FEEDBACK,
                  "source_baseline": "../candid-demo/results.json#angry",
                  "initial_light": original["actual_light"], "manually_retained_light": FINAL,
                  "manually_retained_track": "angry-thunder-god-preview",
                  "saved_episode_id": saved["episode_id"], "music_feedback_ids": [rejected, selected, liked],
                  "same_video": original["case"]["video"], "same_expression": original["case"]["expression"],
                  "same_reference": source["reference"], "decision": result}
        (OUT / "feedback-run.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        store.close()
    print(json.dumps({"target": result["target"], "music": result["music"], "reason": result["reason"],
                      "memory_count": result["personal_memory_count"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

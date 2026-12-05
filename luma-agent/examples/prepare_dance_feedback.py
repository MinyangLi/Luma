"""Generate the requested dance response without touching formal user memory."""
import argparse
import json
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from luma_agent.agent import Agent
from luma_agent.config import Config, load_env
from luma_agent.storage import Store


def main():
    source = json.loads((ROOT / "results/candid-demo/results.json").read_text())
    happy = next(c for c in source["cases"] if c["case"]["id"] == "happy")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--references", type=Path, default=Path.home() / "Downloads/dance-scene-references.json")
    raw = json.loads(parser.parse_args().references.read_text())
    expression = "I'm so happy I want to dance! Could you switch to a waltz? Keep the current lighting."
    load_env()
    with tempfile.TemporaryDirectory(prefix="luma-dance-") as temporary:
        config = Config()
        config.db = Path(temporary) / "demo.sqlite3"
        store = Store(config.db)
        agent = Agent(store, config)
        user = "dance_feedback_demo"
        bundle = agent.scenes.save(user, "dance-demo", raw["current_light"], "living", raw["references"])
        print("Generating dance feedback response from nine current-scene references...", flush=True)
        result = agent.decide({"request_id": str(uuid4()), "user_id": user, "perception": happy["perception"],
                               "goal": "adaptive", "instruction": expression, "scene_reference_id": bundle["id"],
                               "context": {"room": "living", "time_period": "evening", "current_light": raw["current_light"],
                                           "current_music": {"action": "play", "status": "playing", "played": True,
                                                             "track_id": "happy-mozart-k525-allegro"}}})
        assert result["engine"] == "vision_llm", result.get("warnings")
        assert result["music"]["action"] == "play"
        assert result["music"]["track_id"] == "happy-second-waltz-preview", result["music"]
        assert result["target"] is None or result["target"] == raw["current_light"], result["target"]
        report = {"feedback_is_scripted_demonstration": True, "formal_memory_modified": False,
                  "feedback_text": expression, "current_light": raw["current_light"], "decision": result}
        out = ROOT / "results/complete-demo-en/dance-feedback-run.json"
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        store.close()
    print(json.dumps({"decision": result["decision"], "music": result["music"], "light": result["target"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

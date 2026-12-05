"""Local catalogue, validated music decisions and separate feedback retrieval."""
import copy
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from . import schema
from .config import ROOT
from .retrieval import bm25, scope_matches
from .storage import encode, now

CATEGORIES = {"calm": "平静", "happy": "兴奋／开心", "angry": "愤怒"}
TAGS = {
    "calm-clair-de-lune": ["钢琴", "舒展", "柔和", "无人声"],
    "calm-reverie": ["钢琴", "梦幻", "流动", "无人声"],
    "calm-gymnopedie-1": ["钢琴", "缓慢", "留白", "无人声"],
    "happy-mozart-k525-allegro": ["弦乐", "古典", "明快", "轻盈", "无人声"],
    "happy-the-entertainer": ["钢琴", "Ragtime", "轻快", "切分节奏", "无人声"],
    "happy-second-waltz-preview": ["管弦乐", "圆舞曲", "舞动", "无人声"],
    "angry-thunder-god-preview": ["旋律死亡金属", "嘶吼人声", "重型吉他"],
    "angry-stranded-preview": ["金属", "人声", "厚重", "紧绷"],
    "angry-fuel-live-preview": ["重型摇滚", "金属", "人声", "现场版"],
}


def model_music_data(value):
    """Strip retired loudness fields from legacy records."""
    if isinstance(value, dict):
        return {key: model_music_data(item) for key, item in value.items() if key not in ("volume", "text")}
    if isinstance(value, list):
        return [model_music_data(item) for item in value]
    return value


class Music:
    def __init__(self, store, directory=None):
        self.store = store
        self.directory = Path(directory or ROOT / "data/music-library")
        source = self.directory / "catalog.json"
        self.tracks = {}
        for t in json.loads(source.read_text())["tracks"] if source.exists() else []:
            playback = t.get("playback_alternative", t)
            file = (self.directory / playback["file"]).resolve()
            if self.directory.resolve() not in file.parents or not file.is_file():
                continue
            self.tracks[t["id"]] = {"id": t["id"], "title": t["title"], "artist": t["artist"],
                "category": t["category"], "tags": TAGS.get(t["id"], []),
                "duration_seconds": playback["duration_seconds"], "preview": t["kind"] == "official_preview",
                "source": t["source"], "credit": t["credit"], "rights": t["rights"],
                "url": "/api/music/audio/" + t["id"], "file": str(file)}

    def catalogue(self):
        return [{k: v for k, v in t.items() if k != "file"} for t in self.tracks.values()]

    def auto_enabled(self, user):
        with self.store.lock:
            prefs = self.store.documents(user, "music_preference")
        return prefs[0]["auto_enabled"] if prefs else True

    def context(self, request):
        with self.store.lock:
            episodes = [model_music_data(e) for e in self.store.documents(request["user_id"], "music_episode")
                        if e.get("action") != "volume"][:200]
            prefs = self.store.documents(request["user_id"], "music_preference")
        for episode in episodes:
            episode["text"] = encode(episode)
        query = encode({"emotion": request["perception"]["emotion"], "expression": request["instruction"], "scope": request["scope"]})
        scores = bm25(query, [e["text"] for e in episodes])
        for i, e in enumerate(episodes):
            scores[i] += 3 * (e.get("emotion") == request["perception"]["emotion"])
            scores[i] += 2 * scope_matches(e["scope"], request["scope"])
        ranked = sorted(zip(episodes, scores), key=lambda x: x[1], reverse=True)
        picked = [e for e, _ in ranked[:6]]
        # Keep recent corrections and negative evidence visible even when vocabulary differs.
        picked += episodes[:3] + [e for e, _ in ranked if e["action"] == "dislike"][:2]
        picked = list({e["id"]: e for e in picked}.values())
        return {"catalogue": self.catalogue(), "current": model_music_data(request.get("current_music", {})),
                "auto_enabled": prefs[0]["auto_enabled"] if prefs else True,
                "preferences": prefs, "memories": picked, "retrieval_mode": "bm25"}

    def validate(self, value, context):
        schema.object_value(value, "music")
        action = value.get("action")
        schema.require(action in ("play", "keep", "stop"), "音乐 action 无效")
        reason = schema.text(value.get("reason", ""), "music.reason", 500)
        ids = value.get("memory_ids", [])
        allowed = {x["id"] for x in context["memories"] + context["preferences"]}
        schema.require(isinstance(ids, list) and all(isinstance(x, str) and x in allowed for x in ids), "音乐引用了未知记忆")
        if not context["auto_enabled"]:
            return {"action": "stop", "track_id": None,
                    "reason": "已按你的设置关闭自动配乐。", "memory_ids": ids}
        if action != "play":
            return {"action": action, "track_id": None, "reason": reason, "memory_ids": ids}
        tid = value.get("track_id")
        schema.require(isinstance(tid, str) and tid in self.tracks, "曲目不在本地曲库中")
        return {"action": action, "track_id": tid, "reason": reason, "memory_ids": ids}

    def remember(self, user, snapshot, action, comment=""):
        """Only explicit user events enter RAG; playback ACKs never enter preference memory."""
        episode = {"id": "music_episode_" + uuid4().hex, "kind": "music_episode", "user_id": user,
            "scope": snapshot["scope"], "emotion": snapshot.get("emotion"),
            "user_expression": snapshot.get("user_expression", ""), "session_id": snapshot.get("session_id"),
            "command_id": snapshot.get("command_id"), "decision_id": snapshot.get("decision_id"),
            "proposed_music": model_music_data(snapshot.get("proposed_music")),
            "track_id": snapshot.get("track_id"), "category": snapshot.get("category"),
            "played": snapshot.get("played", False), "action": action, "comment": comment,
            "created_at": now()}
        if action in ("like", "dislike"):
            episode["id"] = "music_rating_" + hashlib.sha256(encode([user, snapshot.get("trial_id", snapshot.get("command_id"))]).encode()).hexdigest()[:24]
        episode["text"] = encode(episode)
        with self.store.transaction():
            self.store.save_document(episode)
            if action in ("disable_auto", "enable_auto"):
                pref = {"id": "music_pref_" + hashlib.sha256(user.encode()).hexdigest()[:24],
                    "kind": "music_preference", "user_id": user, "auto_enabled": action == "enable_auto",
                    "text": "用户明确" + ("开启" if action == "enable_auto" else "关闭") + "自动配乐。",
                    "evidence_ids": [episode["id"]], "created_at": now()}
                self.store.save_document(pref)
        return episode["id"]


def initial_music():
    return {"revision": 0, "command_id": None, "track_id": None,
            "action": "keep", "status": "idle", "played": False, "reason": "生成环境后自动配乐。"}


def music_command(m, sid, choice, origin, decision_id=None):
    old = model_music_data(m.setdefault("music", initial_music()))
    choice = model_music_data(choice)
    tid = choice.get("track_id", old.get("track_id"))
    current = {**old, **choice, "revision": old["revision"] + 1, "command_id": "music_" + uuid4().hex,
               "status": "pending", "origin": origin, "decision_id": decision_id or old.get("decision_id"),
               "played": old.get("played", False) if tid == old.get("track_id") else False}
    if origin == "agent":
        current["proposed_music"] = copy.deepcopy(choice)
        current["played"] = False
    current.update(scope=copy.deepcopy(m["context"]), emotion=(m.get("perception") or {}).get("emotion"),
                   user_expression=m.get("instruction", ""), session_id=sid)
    if origin == "agent" or (choice.get("action") == "play" and tid != old.get("track_id")):
        current["trial_id"] = current["command_id"]
        current.pop("feedback_id", None); current.pop("feedback_action", None)
    current.pop("error", None)
    m["music"] = current
    return current

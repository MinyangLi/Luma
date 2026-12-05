"""v3 execution protocol plus asynchronous Agent decisions and feedback memory."""
import copy
import json
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from . import schema
from .storage import encode
from .v3_core import Engine, APIError
from .music import initial_music, music_command, model_music_data, CATEGORIES

BASE = {"brightness": 65, "temperature": 4000, "color": "#EDC58C"}


class Simulation:
    def __init__(self, agent, path):
        self.agent = agent
        self.lock = threading.RLock()
        self.engine = Engine()
        self.meta = {}
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="luma")
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, state TEXT NOT NULL, metadata TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS requests(kind TEXT, session_id TEXT, id TEXT, payload TEXT, PRIMARY KEY(kind,session_id,id))")
        for sid, state, meta in self.db.execute("SELECT * FROM sessions"):
            s = json.loads(state); s["acked"] = set(s["acked"])
            if s.get("command", {}) and s["command"]["status"] == "pending":
                s["command"]["status"] = "interrupted"
            self.engine.sessions[sid] = s
            m = json.loads(meta)
            if "music" in m:
                m["music"] = model_music_data(m["music"])
                if m["music"].get("action") == "volume":
                    m["music"]["action"] = "keep"
                m["music"]["reason"] = "播放已选曲目。"
                if m["music"].get("track_id") and m["music"]["track_id"] not in agent.music.tracks:
                    music_command(m, sid, {"action": "stop", "track_id": None,
                                          "reason": "该曲目已从曲库移除，请选择新曲目。"}, "library_update")
            if m.get("music", {}).get("status") in ("pending", "playing"):
                m["music"]["status"] = "interrupted"
            if m["analysis"]["status"] == "processing":
                m["analysis"] = {"status": "interrupted", "message": "服务重启，请重新生成建议"}
            for job in m.get("memory_jobs", {}).values():
                if job["status"] == "processing":
                    job["status"] = "interrupted"
            self.meta[sid] = m
        self.engine.requests = {(k, s, i): p for k, s, i, p in self.db.execute("SELECT * FROM requests")}

    def _save(self, sid):
        s = copy.deepcopy(self.engine.sessions[sid]); s["acked"] = sorted(s["acked"])
        self.db.execute("INSERT OR REPLACE INTO sessions VALUES (?,?,?)", (sid, encode(s), encode(self.meta[sid])))
        self.db.commit()

    def _require(self, sid):
        schema.require(sid in self.meta, "找不到仿真会话", 404)
        return self.engine.sessions[sid], self.meta[sid]

    def _state(self, sid):
        s, m = self._require(sid)
        p = s["proposal"]
        if p and p["status"] in ("proposed", "clarify") and p["expires_at_ms"] < self.engine.clock():
            p["status"] = "expired"
            self.engine.record(s, "proposal_expired", {"proposal_id": p["proposal_id"]})
            self._save(sid)
        return {**self.engine.state(sid), "engine": "visual-feedback-agent-v2", "user_id": m["user_id"],
                "user_expression": m.get("instruction", ""),
                "context": copy.deepcopy(m["context"]), "perception": copy.deepcopy(m["perception"]), "analysis": copy.deepcopy(m["analysis"]),
                "agent_result": copy.deepcopy(m.get("result")), "memory_jobs": copy.deepcopy(m["memory_jobs"]),
                "rated_commands": list(m["rated"]), "scene_references": copy.deepcopy(m.get("scene_references")),
                "music": copy.deepcopy(m.get("music", initial_music())), "music_auto_enabled": m.get("music_auto_enabled", True)}

    def state(self, sid):
        with self.lock:
            return self._state(sid)

    def create(self, raw):
        user = schema.user_id(raw.get("user_id"))
        sid = raw.get("session_id") or "v3-" + uuid4().hex
        scope = schema.scope(raw.get("context"))
        with self.lock:
            if sid in self.meta:
                schema.require(self.meta[sid]["user_id"] == user, "会话用户不匹配", 409)
                return self._state(sid)
            s = self.engine.session(sid); s["actual_light"] = dict(BASE)
            self.meta[sid] = {"user_id": user, "context": scope, "generation": 0,
                              "analysis": {"status": "idle"}, "result": None, "perception": None,
                              "commands": {}, "memory_jobs": {}, "rated": [], "inputs": {}}
            self.meta[sid].update(music=initial_music(), music_auto_enabled=self.agent.music.auto_enabled(user))
            self._save(sid)
            return self._state(sid)

    def context(self, raw):
        scope = schema.scope(raw.get("context"))
        with self.lock:
            s, m = self._require(raw.get("session_id"))
            schema.require(raw.get("expected_revision") == s["revision"], "状态已更新，请重试", 409)
            schema.require(not s["command"] or s["command"]["status"] != "pending", "请等待执行完成", 409)
            m["context"] = scope; m["generation"] += 1
            m["analysis"] = {"status": "idle"}; m["result"] = None; s["proposal"] = None
            m["trial"] = None; m["scene_references"] = None
            self.engine.record(s, "context", scope); self._save(s["session_id"])
            return self._state(s["session_id"])

    def scene_references(self, raw):
        with self.lock:
            s, m = self._require(raw.get("session_id"))
            schema.require(raw.get("expected_revision") == s["revision"], "场景已变化，请重新采集参考图", 409)
            schema.require(not s["command"] or s["command"]["status"] != "pending", "请等灯光停止变化后采集", 409)
            bundle = self.agent.scenes.save(m["user_id"], s["session_id"], s["actual_light"], m["context"]["room"], raw)
            m["scene_references"] = bundle; m["render_context"] = bundle["render_context"]
            self._save(s["session_id"])
            return bundle

    def perceive(self, raw):
        rid = schema.uuid_value(raw.get("request_id"))
        perception = schema.perception(raw.get("perception"))
        instruction = schema.text(raw.get("instruction", ""), "instruction", 500)
        sid = raw.get("session_id")
        with self.lock:
            s, m = self._require(sid)
            canonical = encode(raw)
            if rid in m["inputs"]:
                schema.require(m["inputs"][rid] == canonical, "请求编号内容冲突", 409)
                return self._state(sid)
            schema.require(s["mode"] == "assist", "请先恢复建议模式", 409)
            schema.require(not s["command"] or s["command"]["status"] != "pending", "请等待灯光执行完成", 409)
            bundle = self.agent.scenes.load(raw.get("scene_reference_id"), m["user_id"])
            schema.require(bundle["session_id"] == sid, "参考图不属于当前会话", 409)
            current = next(f for f in bundle["frames"] if f["id"] == "current")
            schema.require(current["light"] == schema.light(s["actual_light"]) and bundle["render_context"]["room"] == m["context"]["room"], "参考图已过期，请重新采集", 409)
            schema.require(all(bundle["render_context"].get(k) == m.get("render_context", {}).get(k) for k in ("renderer", "zones")), "灯光分区已改变，请重新采集", 409)
            m["generation"] += 1; token = m["generation"]
            m["inputs"][rid] = canonical; m["perception"] = perception; m["instruction"] = instruction
            m["analysis"] = {"status": "processing", "request_id": rid}; m["result"] = None
            s["proposal"] = None; m["trial"] = None
            data = {"request_id": rid, "user_id": m["user_id"], "perception": perception,
                    "goal": m["context"]["goal"], "instruction": instruction, "scene_reference_id": bundle["id"],
                    "context": {"room": m["context"]["room"], "time_period": m["context"]["time_period"],
                                "current_music": copy.deepcopy(m.get("music", initial_music())),
                                "current_light": copy.deepcopy(s["actual_light"])}}
            self.engine.record(s, "perception", {"request_id": rid, "goal": data["goal"], "perception": perception})
            self._save(sid)
            self.pool.submit(self._decide, sid, token, data)
            return self._state(sid)

    def _decide(self, sid, token, data):
        try:
            result = self.agent.decide(data)
            self.agent.close_external_decision(result["decision_id"], data["user_id"])
            with self.lock:
                s, m = self._require(sid)
                if token != m["generation"] or s["mode"] != "assist":
                    self.engine.record(s, "result_discarded", {"decision_id": result["decision_id"]})
                    self._save(sid); return
                m["result"] = result; m["analysis"] = {"status": "ready", "request_id": data["request_id"]}
                choice = result.get("music", {})
                current_music = m.get("music", initial_music())
                if (choice.get("action") in ("play", "stop") and
                        current_music["revision"] == data["context"]["current_music"]["revision"]):
                    if not m.get("music_auto_enabled", True):
                        choice = {"action": "stop", "track_id": None, "reason": "自动配乐已关闭。"}
                    chosen = self.agent.music.tracks.get(choice.get("track_id"), {})
                    music_command(m, sid, {**choice, "category": chosen.get("category")}, "agent", result["decision_id"])
                if result["decision"] == "propose":
                    m["trial"] = {"decision_id": result["decision_id"], "before_light": data["context"]["current_light"],
                                  "proposed_light": result["target"], "render_context": m.get("render_context", {})}
                if result["decision"] != "hold":
                    now = self.engine.clock()
                    s["proposal"] = {"proposal_id": result["decision_id"], "created_at_ms": now,
                        "expires_at_ms": now + 120000, "status": "proposed" if result["decision"] == "propose" else "clarify",
                        "label": "环境建议", "reason": result["reason"], "reply": result["reason"],
                        "target": result["target"], "source": "agent", "transition_ms": int(result["duration"] * 1000)}
                self.engine.record(s, "agent_result", result); self._save(sid)
        except Exception:
            with self.lock:
                s, m = self._require(sid)
                if token == m["generation"]:
                    m["analysis"] = {"status": "error", "message": "建议生成失败，请重试"}
                    self.engine.record(s, "agent_error", {}); self._save(sid)

    def _command_context(self, s, m, proposed=None):
        result = m.get("result") or {}
        trial = m.get("trial") or {}
        return {"user_id": m["user_id"], "scope": result.get("scope") or dict(m["context"]),
                "user_expression": m.get("instruction", ""),
                "session_id": s["session_id"], "perception": copy.deepcopy(m["perception"]),
                "decision_id": trial.get("decision_id"), "before_light": copy.deepcopy(trial.get("before_light", s["actual_light"])),
                "proposed_light": copy.deepcopy(trial.get("proposed_light") or proposed or s["actual_light"]),
                "render_context": copy.deepcopy(m.get("render_context", {})),
                "proposal_render_context": copy.deepcopy(trial.get("render_context", {}))}

    def music_call(self, kind, raw):
        schema.require("volume" not in raw, "音乐接口不支持此参数")
        rid = schema.uuid_value(raw.get("request_id"))
        sid = raw.get("session_id")
        with self.lock:
            s, m = self._require(sid)
            requests = m.setdefault("music_requests", {})
            key = kind + ":" + rid
            if key in requests:
                schema.require(requests[key] == encode(raw), "音乐请求编号内容冲突", 409)
                return self._state(sid)
            music = m.setdefault("music", initial_music())
            action = raw.get("action")
            comment = schema.text(raw.get("comment", ""), "comment", 500)
            if kind == "ack":
                status = raw.get("status")
                schema.require(status in ("playing", "paused", "ended", "stopped", "blocked", "error"), "音乐播放状态无效")
                # A delayed ACK must not alter a newer track or command.
                if raw.get("command_id") != music["command_id"]:
                    return self._state(sid)
                if status == "playing":
                    schema.require(music.get("track_id") in self.agent.music.tracks and music["action"] not in ("stop", "pause"), "没有待播放曲目", 409)
                    music["played"] = True
                music["status"] = status
                music["error"] = schema.text(raw.get("error", ""), "error", 300)
            else:
                schema.require(raw.get("expected_revision") == music["revision"], "音乐状态已更新，请重试", 409)
                if kind == "feedback":
                    schema.require(raw.get("command_id") == music["command_id"], "评分曲目已改变", 409)
                    schema.require(action in ("like", "dislike", "comment"), "音乐反馈无效")
                    schema.require(music.get("played"), "请先播放再评价曲目", 409)
                    schema.require(action != "comment" or bool(comment.strip()), "请输入音乐感受")
                    eid = self.agent.music.remember(m["user_id"], music, action, comment)
                    music["feedback_id"] = eid; music["feedback_action"] = action
                    music["revision"] += 1
                elif kind == "action":
                    schema.require(action in ("play", "pause", "stop", "next", "select", "disable_auto", "enable_auto"), "音乐操作无效")
                    snapshot = {**music, "scope": music.get("scope", m["context"]), "session_id": sid,
                                "emotion": (m.get("perception") or {}).get("emotion"), "user_expression": m.get("instruction", "")}
                    choice = {"action": action, "track_id": music.get("track_id")}
                    event = None
                    if action in ("select", "next", "play"):
                        tid = raw.get("track_id", music.get("track_id"))
                        if action == "next" or (action == "select" and "track_id" not in raw):
                            category = raw.get("category", music.get("category") or "calm")
                            schema.require(category in CATEGORIES, "音乐类别无效")
                            choices = [t["id"] for t in self.agent.music.tracks.values() if t["category"] == category]
                            schema.require(bool(choices), "该类别没有可播放曲目")
                            index = choices.index(music.get("track_id")) + 1 if music.get("track_id") in choices else 0
                            tid = choices[index % len(choices)]
                        schema.require(isinstance(tid, str) and tid in self.agent.music.tracks, "请选择曲目")
                        choice.update(action="play", track_id=tid, category=self.agent.music.tracks[tid]["category"])
                        event = "skip" if action == "next" else "select" if action == "select" else None
                    elif action in ("stop", "disable_auto"):
                        choice["action"] = "stop"
                        event = "silence_once" if action == "stop" else action
                    elif action == "enable_auto":
                        choice["action"] = "keep"
                        event = action
                    if event:
                        if event == "select":
                            snapshot.update(track_id=choice["track_id"], category=choice["category"], played=False)
                        self.agent.music.remember(m["user_id"], snapshot, event, comment)
                    if action in ("enable_auto", "disable_auto"):
                        m["music_auto_enabled"] = action == "enable_auto"
                    music_command(m, sid, choice, "user")
                else:
                    raise schema.ValidationError("未知音乐操作")
            requests[key] = encode(raw)
            self.engine.record(s, "music_" + kind, {"action": action, "command_id": m["music"]["command_id"], "status": m["music"]["status"]})
            self._save(sid)
            return self._state(sid)

    def call(self, kind, raw):
        sid = raw.get("session_id")
        with self.lock:
            s, m = self._require(sid)
            key = (kind, sid, raw.get("request_id"))
            repeated = key in self.engine.requests
            raw = dict(raw)
            render_context = raw.pop("render_context", None)
            if render_context is not None:
                self.agent.scenes.context(render_context, m["context"]["room"])
            render_key = kind + ":" + str(raw.get("request_id"))
            previous_render = m.setdefault("render_inputs", {}).get(render_key)
            if repeated:
                schema.require(previous_render == render_context, "请求编号对应了不同渲染上下文", 409)
            old_proposal = copy.deepcopy(s["proposal"])
            context = self._command_context(s, m, old_proposal.get("target") if old_proposal else None)
            try:
                self.engine.call(kind, raw)
            except APIError as error:
                raise schema.ValidationError(error.message, error.status) from None
            if not repeated:
                m["render_inputs"][render_key] = render_context
                if render_context is not None:
                    m["render_context"] = render_context; context["render_context"] = copy.deepcopy(render_context)
                self.db.execute("INSERT INTO requests VALUES (?,?,?,?)", (*key, self.engine.requests[key]))
                if kind == "Action":
                    action = raw["action"]
                    if action in ("manual", "pause", "resume"):
                        m["generation"] += 1
                        if m["analysis"]["status"] == "processing":
                            m["analysis"] = {"status": "cancelled"}
                    if action in ("confirm", "manual"):
                        c = s["command"]
                        if action == "confirm":
                            c["transition_ms"] = old_proposal.get("transition_ms", 4000)
                        elif not m.get("trial"):
                            context["proposed_light"] = dict(c["target"])
                        context["command_id"] = c["command_id"]
                        context["command_origin"] = action
                        m["commands"][c["command_id"]] = context
                    if action == "reject" and old_proposal and old_proposal["target"] and m["perception"]:
                        jobid = "reject-" + raw["request_id"]
                        payload = {**context, "event_id": str(uuid4()), "outcome": "rejected", "rating": None, "final_light": None}
                        m["memory_jobs"][jobid] = {"status": "processing", "payload": payload}
                        self.pool.submit(self._remember, sid, jobid, payload)
                        m["trial"] = None
                if kind == "Ack":
                    c = m["commands"].get(raw["command_id"])
                    if c is not None:
                        c["actual_light"] = dict(raw["actual_light"]); c["execution_status"] = raw["status"]
                if kind == "Feedback":
                    cid = raw["command_id"]
                    c = m["commands"].get(cid)
                    if c and c["perception"]:
                        payload = {**c, "event_id": str(uuid4()), "outcome": "retained", "rating": raw["rating"],
                                   "final_light": dict(c["actual_light"])}
                        m["memory_jobs"][cid] = {"status": "processing", "payload": payload}
                        self.pool.submit(self._remember, sid, cid, payload)
                    else:
                        m["memory_jobs"][cid] = {"status": "recorded", "message": "已记录评分；本次未提供感知输入，不更新情绪关联记忆"}
                    m["rated"].append(cid)
                    m["trial"] = None
                self._save(sid)
            return self._state(sid)

    def _remember(self, sid, jobid, payload):
        try:
            result = self.agent.remember_simulation(payload)
            update = {"status": "saved", "result": result}
        except Exception:
            update = {"status": "error", "message": "记忆更新失败，可重试"}
        with self.lock:
            s, m = self._require(sid)
            m["memory_jobs"][jobid].update(update)
            self.engine.record(s, "memory_update", {"job_id": jobid, **update}); self._save(sid)

    def retry_memory(self, raw):
        with self.lock:
            s, m = self._require(raw.get("session_id"))
            jobid = raw.get("job_id"); job = m["memory_jobs"].get(jobid)
            schema.require(job and job["status"] in ("error", "interrupted"), "没有可重试的记忆任务", 409)
            job["status"] = "processing"; self._save(s["session_id"])
            self.pool.submit(self._remember, s["session_id"], jobid, copy.deepcopy(job["payload"]))
            return self._state(s["session_id"])

    def export(self, sid):
        with self.lock:
            s, m = self._require(sid)
            return {"state": self._state(sid), "events": copy.deepcopy(s["events"]), "schema_version": "luma-agent-v3-1"}

    def close(self):
        self.pool.shutdown(wait=True)
        self.db.close()

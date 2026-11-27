"""Measured feedback distributions, not hardcoded adjustment steps or training."""
import statistics


def positive(episode):
    return episode["outcome"] == "retained" and (episode.get("rating") is None or episode["rating"] >= 4)


def feedback_scale(episodes, scope, render_context=None):
    # Actual feedback remains authoritative even if it did not rank in RAG's top K.
    relevant = [e for e in episodes if e["scope"] == scope
                and e["outcome"] in ("retained", "rejected", "undone")][:30]
    observations = []
    for episode in relevant:
        before, proposed, final = (episode.get(k) for k in ("before_light", "proposed_light", "final_light"))
        net = {k: final[k] - before[k] for k in ("brightness", "temperature")} if final else None
        has_proposal = episode.get("has_agent_proposal", bool(episode.get("decision_id")))
        correction = {k: final[k] - proposed[k] for k in ("brightness", "temperature")} if final and has_proposal else None
        old_render = episode.get("render_context") or {}
        comparable = bool(render_context and old_render and all(
            old_render.get(k) == render_context.get(k) for k in ("room", "zones", "renderer")))
        proposal_render = episode.get("proposal_render_context") or old_render
        correction_comparable = comparable and all(proposal_render.get(k) == old_render.get(k) for k in ("room", "zones", "renderer"))
        observations.append({"id": episode["id"], "before": before, "proposed": proposed, "final": final,
            "rating": episode.get("rating"), "outcome": episode["outcome"], "emotion": episode["perception"]["emotion"],
            "comment": episode.get("comment", ""), "net_change": net, "user_correction": correction,
            "command_origin": episode.get("command_origin"), "has_agent_proposal": has_proposal,
            "color_changed_by_user": bool(final and has_proposal and final["color"] != proposed["color"]),
            "render_context": old_render, "comparable_render": comparable,
            "correction_comparable": correction_comparable, "proposal_render_context": proposal_render,
            "positive": positive(episode), "updated_at": episode["updated_at"]})
    # Only known matching render conditions are aggregated. Legacy feedback is
    # retained as individual evidence with an explicit unknown-context marker.
    good = [o for o in observations if o["positive"] and o["comparable_render"] and o["final"]]
    def distribution(values):
        return {"min": min(values), "median": statistics.median(values), "max": max(values)} if values else None
    ranges = {key: {field: distribution([o[field][key] for o in good if o[field] is not None
                                       and (field == "final" or o["correction_comparable"])])
                    for field in ("final", "net_change", "user_correction")}
              for key in ("brightness", "temperature")}
    return {"scope": scope, "sample_count": len(observations), "comparable_positive_count": len(good),
            "evidence_level": "none" if not observations else "limited" if len(good) < 3 else "repeated",
            "learned_ranges": ranges, "observations": observations,
            "rule": "同一上下文的实际评分与修正优先；范围是证据而非硬边界；中性3分不进入正向统计。"}

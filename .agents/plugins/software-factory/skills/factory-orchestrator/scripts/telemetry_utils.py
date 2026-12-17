"""Shared token-telemetry, model-pricing, and AC-efficiency helpers for Software Factory.

Python 3.8+ standard-library only, UTF-8 safe, Windows/POSIX path safe.
Extracts only numeric token counts, turn counts, and model identifiers from
transcripts—never raw prompt, thinking, or tool-call text.
"""

import copy
import json
import math
import os
import re
from pathlib import Path

__all__ = [
    "load_pricing_config",
    "resolve_model_rates",
    "resolve_brain_dir",
    "parse_transcript_usage",
    "collect_run_token_metrics",
    "extract_ac_counts",
    "compute_efficiency_ratios",
]

_SAFE_UNKNOWN_RATE = {
    "inputPer1M": 1.0,
    "cacheReadPer1M": 0.1,
    "outputPer1M": 6.0,
}

_DEFAULT_PRICING_CONFIG = {
    "schemaVersion": "1.0",
    "currency": "USD",
    "models": {
        "gemini-3-pro": {"inputPer1M": 2.0, "cacheReadPer1M": 0.2, "outputPer1M": 12.0},
    },
    "modelPatterns": [
        {"pattern": ".*neon.*", "inputPer1M": 2.0, "cacheReadPer1M": 0.2, "outputPer1M": 12.0},
        {"pattern": ".*flash[_-]?lite.*", "inputPer1M": 0.1, "cacheReadPer1M": 0.01, "outputPer1M": 0.4},
        {"pattern": ".*flash.*", "inputPer1M": 0.3, "cacheReadPer1M": 0.03, "outputPer1M": 2.5},
    ],
    "tierFallbacks": {
        "pro": {"inputPer1M": 2.0, "cacheReadPer1M": 0.2, "outputPer1M": 12.0},
        "flash": {"inputPer1M": 0.3, "cacheReadPer1M": 0.03, "outputPer1M": 2.5},
        "flash_lite": {"inputPer1M": 0.1, "cacheReadPer1M": 0.01, "outputPer1M": 0.4},
        "inherit": {"inputPer1M": 1.0, "cacheReadPer1M": 0.1, "outputPer1M": 6.0},
        "unknown": {"inputPer1M": 1.0, "cacheReadPer1M": 0.1, "outputPer1M": 6.0},
    },
}

_AC_LINE_RE = re.compile(
    r"(?m)^\s*(?:[-*]\s+|\d+\.\s+|\|\s*)?(?:\*\*)?AC-(\d+)(?:\*\*)?(?:\s*\([^)]*\))?(?:\*\*)?\s*(?::|\|)"
)
_AC_WORD_RE = re.compile(r"\bAC-\d+\b")


def _safe_float(value, default=None):
    if value is None or isinstance(value, bool):
        return default
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(num):
        return default
    return num


def _nonneg_int(value):
    num = _safe_float(value, default=0.0)
    if num <= 0.0:
        return 0
    return int(num)


def _normalize_rate(rate_obj, fallback=None):
    base = fallback if isinstance(fallback, dict) else _SAFE_UNKNOWN_RATE
    if not isinstance(rate_obj, dict):
        return {
            "inputPer1M": float(base["inputPer1M"]),
            "cacheReadPer1M": float(base["cacheReadPer1M"]),
            "outputPer1M": float(base["outputPer1M"]),
        }
    out = {}
    for key in ("inputPer1M", "cacheReadPer1M", "outputPer1M"):
        val = _safe_float(rate_obj.get(key), default=None)
        if val is None or val < 0.0:
            val = float(base[key])
        out[key] = float(val)
    return out


def _read_json_dict(file_path):
    if not file_path:
        return None
    try:
        p = Path(file_path)
        if not p.is_file():
            return None
        with open(p, "r", encoding="utf-8-sig", errors="replace") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, PermissionError, ValueError, TypeError):
        return None


def _try_load_pricing(file_path):
    data = _read_json_dict(file_path)
    if not isinstance(data, dict):
        return None
    if any(k in data for k in ("models", "modelPatterns", "tierFallbacks")):
        return data
    return None


def _infer_workspace_root(run_path):
    try:
        rp = Path(run_path)
        if rp.parent.name == "runs" and rp.parent.parent.name == "factory":
            return rp.parent.parent.parent
    except (OSError, ValueError):
        pass
    return None


def load_pricing_config(workspace_root, plugin_root, pricing_path=None):
    """Load pricing config with precedence: explicit path -> workspace override -> plugin template -> default."""
    ws_path = Path(str(workspace_root)).expanduser() if workspace_root else None
    pl_path = Path(str(plugin_root)).expanduser() if plugin_root else None

    if pricing_path is not None and str(pricing_path).strip():
        cand = Path(str(pricing_path).strip()).expanduser()
        if not cand.is_absolute() and ws_path is not None:
            cand = ws_path / cand
        loaded = _try_load_pricing(cand)
        if loaded is not None:
            return loaded

    if ws_path is not None:
        loaded = _try_load_pricing(ws_path / "factory" / "config" / "model-pricing.json")
        if loaded is not None:
            return loaded

    plugin_candidates = []
    if pl_path is not None:
        plugin_candidates.append(pl_path / "templates" / "model-pricing.json")
    try:
        bundled_tpl = Path(__file__).resolve().parents[3] / "templates" / "model-pricing.json"
        plugin_candidates.append(bundled_tpl)
    except (IndexError, OSError):
        pass

    for cand in plugin_candidates:
        loaded = _try_load_pricing(cand)
        if loaded is not None:
            return loaded

    return copy.deepcopy(_DEFAULT_PRICING_CONFIG)


def resolve_model_rates(model_name, model_tier, pricing_config):
    """Resolve per-1M USD token rates by exact model, regex pattern, or tier fallback."""
    cfg = pricing_config if isinstance(pricing_config, dict) else _DEFAULT_PRICING_CONFIG
    model_str = str(model_name or "").strip()

    models_map = cfg.get("models")
    if model_str and isinstance(models_map, dict):
        if model_str in models_map:
            return _normalize_rate(models_map[model_str])
        model_lower = model_str.lower()
        for k, v in models_map.items():
            if str(k).strip().lower() == model_lower:
                return _normalize_rate(v)

    patterns = cfg.get("modelPatterns")
    if model_str and isinstance(patterns, list):
        for item in patterns:
            if not isinstance(item, dict):
                continue
            pat = item.get("pattern")
            if not pat:
                continue
            try:
                if re.search(str(pat), model_str, re.I):
                    return _normalize_rate(item)
            except re.error:
                continue

    tier_norm = str(model_tier or "").strip().lower() or "unknown"
    tier_fallbacks = cfg.get("tierFallbacks")
    if isinstance(tier_fallbacks, dict):
        if tier_norm in tier_fallbacks:
            return _normalize_rate(tier_fallbacks[tier_norm])
        for k, v in tier_fallbacks.items():
            if str(k).strip().lower() == tier_norm:
                return _normalize_rate(v)
        if "unknown" in tier_fallbacks:
            return _normalize_rate(tier_fallbacks["unknown"])

    default_tiers = _DEFAULT_PRICING_CONFIG["tierFallbacks"]
    return _normalize_rate(default_tiers.get(tier_norm, default_tiers["unknown"]))


def resolve_brain_dir(brain_dir=None):
    """Resolve Antigravity brain directory from explicit arg, ANTIGRAVITY_BRAIN_DIR, or ~/.gemini/antigravity/brain."""
    if brain_dir is not None and str(brain_dir).strip():
        return Path(str(brain_dir).strip()).expanduser()
    env_dir = os.environ.get("ANTIGRAVITY_BRAIN_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    return Path.home() / ".gemini" / "antigravity" / "brain"


def _unreadable_transcript_result():
    return {
        "readable": False,
        "turns": 0,
        "tokens": {
            "input": 0,
            "cacheRead": 0,
            "output": 0,
            "total": 0,
            "cacheHitRatePct": 0.0,
        },
        "estimatedCostUsd": 0.0,
        "byModel": {},
    }


def _calc_cache_hit_rate(inp, cache_read):
    denom = inp + cache_read
    if denom <= 0:
        return 0.0
    return round((float(cache_read) / float(denom)) * 100.0, 1)


def parse_transcript_usage(transcript_path, model_tier="unknown", pricing_config=None):
    """Parse PLANNER_RESPONSE token usage from transcript.jsonl without leaking text content."""
    if not transcript_path:
        return _unreadable_transcript_result()

    try:
        tp = Path(transcript_path)
        if not tp.is_file():
            return _unreadable_transcript_result()
        fh = open(tp, "r", encoding="utf-8", errors="ignore")
    except (OSError, PermissionError, ValueError, TypeError):
        return _unreadable_transcript_result()

    cfg = pricing_config if isinstance(pricing_config, dict) else load_pricing_config(None, None)

    turns = 0
    total_input = 0
    total_cache_read = 0
    total_output = 0
    total_cost_raw = 0.0
    by_model_acc = {}

    try:
        with fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except (ValueError, TypeError):
                    continue
                if not isinstance(entry, dict) or entry.get("type") != "PLANNER_RESPONSE":
                    continue

                raw_model = entry.get("model")
                model_name = str(raw_model).strip() if raw_model is not None else ""
                if not model_name:
                    model_name = "unknown"

                inp = _nonneg_int(
                    entry.get("input_tokens") if entry.get("input_tokens") is not None else entry.get("inputTokens")
                )
                cache_read = _nonneg_int(
                    entry.get("cache_read_tokens")
                    if entry.get("cache_read_tokens") is not None
                    else entry.get("cacheReadTokens")
                )
                out = _nonneg_int(
                    entry.get("output_tokens") if entry.get("output_tokens") is not None else entry.get("outputTokens")
                )

                rates = resolve_model_rates(model_name, model_tier, cfg)
                turn_cost = (
                    float(inp) * rates["inputPer1M"]
                    + float(cache_read) * rates["cacheReadPer1M"]
                    + float(out) * rates["outputPer1M"]
                ) / 1_000_000.0

                turns += 1
                total_input += inp
                total_cache_read += cache_read
                total_output += out
                total_cost_raw += turn_cost

                m_acc = by_model_acc.get(model_name)
                if m_acc is None:
                    m_acc = {
                        "turns": 0,
                        "input": 0,
                        "cacheRead": 0,
                        "output": 0,
                        "costRaw": 0.0,
                    }
                    by_model_acc[model_name] = m_acc
                m_acc["turns"] += 1
                m_acc["input"] += inp
                m_acc["cacheRead"] += cache_read
                m_acc["output"] += out
                m_acc["costRaw"] += turn_cost
    except (OSError, PermissionError):
        return _unreadable_transcript_result()

    by_model = {}
    for m_name, m_acc in by_model_acc.items():
        m_total = m_acc["input"] + m_acc["cacheRead"] + m_acc["output"]
        by_model[m_name] = {
            "turns": m_acc["turns"],
            "input": m_acc["input"],
            "cacheRead": m_acc["cacheRead"],
            "output": m_acc["output"],
            "total": m_total,
            "cacheHitRatePct": _calc_cache_hit_rate(m_acc["input"], m_acc["cacheRead"]),
            "estimatedCostUsd": round(m_acc["costRaw"], 6),
        }

    total_tokens = total_input + total_cache_read + total_output
    return {
        "readable": True,
        "turns": turns,
        "tokens": {
            "input": total_input,
            "cacheRead": total_cache_read,
            "output": total_output,
            "total": total_tokens,
            "cacheHitRatePct": _calc_cache_hit_rate(total_input, total_cache_read),
        },
        "estimatedCostUsd": round(total_cost_raw, 6),
        "byModel": by_model,
    }


def _discover_owner_from_active_run_file(active_run_path, run_name):
    data = _read_json_dict(active_run_path)
    if isinstance(data, dict) and str(data.get("runId") or "") == run_name:
        cid = str(data.get("ownerConversationId") or "").strip()
        if cid and cid.lower() != "unknown":
            return cid
    return ""


def _parse_events_conversations(events_path, run_name, checkpoint_data, owner_conversation_id):
    owner_cid = str(owner_conversation_id or "").strip()
    if owner_cid.lower() == "unknown":
        owner_cid = ""

    if not owner_cid and isinstance(checkpoint_data, dict):
        cand = str(
            checkpoint_data.get("ownerConversationId") or checkpoint_data.get("owner_conversation_id") or ""
        ).strip()
        if cand and cand.lower() != "unknown":
            owner_cid = cand

    if not owner_cid:
        owner_cid = _discover_owner_from_active_run_file(events_path.parent.parent.parent / ".active_run", run_name)

    ordered_cids = []
    seen_cids = set()
    cid_meta = {}

    if events_path.is_file():
        try:
            with open(events_path, "r", encoding="utf-8", errors="ignore") as fh:
                for raw_line in fh:
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        ev = json.loads(line)
                    except (ValueError, TypeError):
                        continue
                    if not isinstance(ev, dict):
                        continue

                    cid = str(ev.get("conversationId") or "").strip()
                    if cid and cid.lower() != "unknown":
                        if cid not in seen_cids:
                            seen_cids.add(cid)
                            ordered_cids.append(cid)
                            cid_meta[cid] = {
                                "conversationId": cid,
                                "role": str(ev.get("role") or "unknown"),
                                "phase": str(ev.get("phase") or "unknown"),
                                "modelTier": str(ev.get("modelTier") or ev.get("model_tier") or "unknown"),
                            }

                    if not owner_cid and str(ev.get("tool") or "") == "write_file":
                        ev_args = ev.get("args")
                        if isinstance(ev_args, dict):
                            p_val = str(ev_args.get("Path") or ev_args.get("path") or "").replace("\\", "/")
                            if os.path.basename(p_val) == ".active_run":
                                content_raw = ev_args.get("Content") or ev_args.get("content") or ""
                                if isinstance(content_raw, str) and content_raw.strip():
                                    try:
                                        active_obj = json.loads(content_raw)
                                    except (ValueError, TypeError):
                                        active_obj = None
                                    if isinstance(active_obj, dict) and str(active_obj.get("runId") or "") == run_name:
                                        cand = str(active_obj.get("ownerConversationId") or "").strip()
                                        if cand and cand.lower() != "unknown":
                                            owner_cid = cand
                                        elif cid and cid.lower() != "unknown":
                                            owner_cid = cid
        except (OSError, PermissionError):
            return []

    if owner_cid and owner_cid in seen_cids:
        worker_cids = [c for c in ordered_cids if c != owner_cid]
        if worker_cids:
            ordered_cids = worker_cids

    return [cid_meta[c] for c in ordered_cids]


def _normalize_conversation_entries(raw_entries):
    deduped = []
    seen = set()
    for item in raw_entries:
        if isinstance(item, str):
            cid = item.strip()
            role = "unknown"
            phase = "unknown"
            model_tier = "unknown"
        elif isinstance(item, dict):
            cid = str(item.get("conversationId") or item.get("conversation_id") or "").strip()
            role = str(item.get("role") or "unknown").strip() or "unknown"
            phase = str(item.get("phase") or "unknown").strip() or "unknown"
            model_tier = str(item.get("modelTier") or item.get("model_tier") or "unknown").strip() or "unknown"
        else:
            continue
        if not cid or cid.lower() == "unknown" or cid in seen:
            continue
        seen.add(cid)
        deduped.append({
            "conversationId": cid,
            "role": role,
            "phase": phase,
            "modelTier": model_tier,
        })
    return deduped


def collect_run_token_metrics(
    run_dir,
    agent_conversations=None,
    brain_dir=None,
    pricing_config=None,
    owner_conversation_id=None,
):
    """Aggregate token usage, USD cost, byPhase, and byModel across worker conversations in a run."""
    run_path = Path(run_dir)
    resolved_brain = resolve_brain_dir(brain_dir)
    ws_root = _infer_workspace_root(run_path)
    cfg = pricing_config if isinstance(pricing_config, dict) else load_pricing_config(ws_root, None)

    checkpoint_data = _read_json_dict(run_path / "checkpoint.json")

    raw_entries = agent_conversations
    if raw_entries is None and isinstance(checkpoint_data, dict):
        raw_entries = checkpoint_data.get("agent_conversations")
        if raw_entries is None:
            raw_entries = checkpoint_data.get("agentConversations")

    if isinstance(raw_entries, list) and len(raw_entries) > 0:
        entries = _normalize_conversation_entries(raw_entries)
    else:
        entries = _parse_events_conversations(
            run_path / "traces" / "events.jsonl",
            run_path.name,
            checkpoint_data,
            owner_conversation_id,
        )

    conversations_total = len(entries)
    conversations_readable = 0
    total_turns = 0
    total_input = 0
    total_cache_read = 0
    total_output = 0
    total_cost_raw = 0.0

    by_phase_acc = {}
    by_model_acc = {}

    for entry in entries:
        cid = entry["conversationId"]
        phase = entry["phase"] or "unknown"
        model_tier = entry["modelTier"] or "unknown"

        p_acc = by_phase_acc.get(phase)
        if p_acc is None:
            p_acc = {
                "conversationsTotal": 0,
                "conversationsReadable": 0,
                "turns": 0,
                "input": 0,
                "cacheRead": 0,
                "output": 0,
                "costRaw": 0.0,
            }
            by_phase_acc[phase] = p_acc
        p_acc["conversationsTotal"] += 1

        transcript_path = resolved_brain / cid / ".system_generated" / "logs" / "transcript.jsonl"
        usage = parse_transcript_usage(transcript_path, model_tier=model_tier, pricing_config=cfg)
        if not usage.get("readable"):
            continue

        conversations_readable += 1
        p_acc["conversationsReadable"] += 1
        p_acc["turns"] += usage["turns"]
        p_acc["input"] += usage["tokens"]["input"]
        p_acc["cacheRead"] += usage["tokens"]["cacheRead"]
        p_acc["output"] += usage["tokens"]["output"]
        p_acc["costRaw"] += float(usage["estimatedCostUsd"])

        total_turns += usage["turns"]
        total_input += usage["tokens"]["input"]
        total_cache_read += usage["tokens"]["cacheRead"]
        total_output += usage["tokens"]["output"]
        total_cost_raw += float(usage["estimatedCostUsd"])

        for m_name, m_data in usage.get("byModel", {}).items():
            m_acc = by_model_acc.get(m_name)
            if m_acc is None:
                m_acc = {
                    "turns": 0,
                    "input": 0,
                    "cacheRead": 0,
                    "output": 0,
                    "costRaw": 0.0,
                }
                by_model_acc[m_name] = m_acc
            m_acc["turns"] += m_data["turns"]
            m_acc["input"] += m_data["input"]
            m_acc["cacheRead"] += m_data["cacheRead"]
            m_acc["output"] += m_data["output"]
            m_acc["costRaw"] += float(m_data["estimatedCostUsd"])

    by_phase = {}
    for p_name, p_acc in by_phase_acc.items():
        p_total = p_acc["input"] + p_acc["cacheRead"] + p_acc["output"]
        by_phase[p_name] = {
            "conversationsTotal": p_acc["conversationsTotal"],
            "conversationsReadable": p_acc["conversationsReadable"],
            "turns": p_acc["turns"],
            "input": p_acc["input"],
            "cacheRead": p_acc["cacheRead"],
            "output": p_acc["output"],
            "total": p_total,
            "cacheHitRatePct": _calc_cache_hit_rate(p_acc["input"], p_acc["cacheRead"]),
            "estimatedCostUsd": round(p_acc["costRaw"], 6),
        }

    by_model = {}
    for m_name, m_acc in by_model_acc.items():
        m_total = m_acc["input"] + m_acc["cacheRead"] + m_acc["output"]
        by_model[m_name] = {
            "turns": m_acc["turns"],
            "input": m_acc["input"],
            "cacheRead": m_acc["cacheRead"],
            "output": m_acc["output"],
            "total": m_total,
            "cacheHitRatePct": _calc_cache_hit_rate(m_acc["input"], m_acc["cacheRead"]),
            "estimatedCostUsd": round(m_acc["costRaw"], 6),
        }

    if conversations_total > 0 and conversations_readable == conversations_total:
        token_source = "transcripts"
    elif 0 < conversations_readable < conversations_total:
        token_source = "partial"
    else:
        token_source = "unavailable"

    total_tokens = total_input + total_cache_read + total_output
    return {
        "tokenSource": token_source,
        "conversationsTotal": conversations_total,
        "conversationsReadable": conversations_readable,
        "turns": total_turns,
        "tokens": {
            "input": total_input,
            "cacheRead": total_cache_read,
            "output": total_output,
            "total": total_tokens,
            "cacheHitRatePct": _calc_cache_hit_rate(total_input, total_cache_read),
        },
        "estimatedCostUsd": round(total_cost_raw, 6),
        "byPhase": by_phase,
        "byModel": by_model,
    }


def _extract_ac_ids_from_spec(spec_file_path):
    if not spec_file_path:
        return []
    try:
        sp = Path(spec_file_path)
        if not sp.is_file():
            return []
        raw_spec = sp.read_text(encoding="utf-8", errors="ignore")
    except (OSError, PermissionError):
        return []

    seen = set()
    ordered = []
    for m in _AC_LINE_RE.finditer(raw_spec):
        ac_id = f"AC-{int(m.group(1))}"
        if ac_id not in seen:
            seen.add(ac_id)
            ordered.append(ac_id)
    if not ordered:
        for ac_id in _AC_WORD_RE.findall(raw_spec):
            if ac_id not in seen:
                seen.add(ac_id)
                ordered.append(ac_id)
    return ordered


def extract_ac_counts(run_dir, spec_path=None, workspace_root=None):
    """Extract acTotal and acPassed from verification-passed.json, gate1-approved.json, and spec markdown."""
    run_path = Path(run_dir)
    ver_data = _read_json_dict(run_path / "verification-passed.json")
    gate1_data = _read_json_dict(run_path / "gate1-approved.json")

    ac_passed = 0
    ver_count = 0
    if isinstance(ver_data, dict) and isinstance(ver_data.get("acceptanceCriteria"), list):
        ver_acs = ver_data["acceptanceCriteria"]
        ver_count = len(ver_acs)
        for item in ver_acs:
            if isinstance(item, dict) and str(item.get("status") or "").strip().lower() == "pass":
                ac_passed += 1

    expected_count = 0
    if isinstance(gate1_data, dict) and isinstance(gate1_data.get("acceptanceCriteria"), list):
        seen = set()
        for item in gate1_data["acceptanceCriteria"]:
            ac_id = (
                str(item.get("id") or "").strip()
                if isinstance(item, dict)
                else str(item or "").strip()
            )
            if ac_id and ac_id not in seen:
                seen.add(ac_id)
        expected_count = len(seen)

    if expected_count == 0:
        raw_spec = spec_path
        if not raw_spec and isinstance(gate1_data, dict):
            raw_spec = gate1_data.get("specPath")
        if not raw_spec and isinstance(ver_data, dict):
            raw_spec = ver_data.get("specPath")

        if raw_spec and str(raw_spec).strip():
            sp = Path(str(raw_spec).strip()).expanduser()
            if not sp.is_absolute():
                ws = Path(str(workspace_root)).expanduser() if workspace_root else _infer_workspace_root(run_path)
                if ws is not None:
                    sp = ws / sp
            expected_count = len(_extract_ac_ids_from_spec(sp))

    ac_total = max(expected_count, ver_count)
    return {
        "acTotal": int(ac_total),
        "acPassed": int(ac_passed),
    }


def compute_efficiency_ratios(
    total_duration_sec,
    tool_calls,
    tokens_total,
    estimated_cost_usd,
    ac_total,
    ac_passed,
):
    """Compute per-AC efficiency ratios, returning None for all fields when ac_passed <= 0."""
    del ac_total  # Retained in signature for caller symmetry with extract_ac_counts.
    if ac_passed is None or isinstance(ac_passed, bool):
        return {
            "costPerAcUsd": None,
            "tokensPerAc": None,
            "durationPerAcSec": None,
            "toolCallsPerAc": None,
        }
    try:
        passed_int = int(ac_passed)
    except (TypeError, ValueError):
        passed_int = 0

    if passed_int <= 0:
        return {
            "costPerAcUsd": None,
            "tokensPerAc": None,
            "durationPerAcSec": None,
            "toolCallsPerAc": None,
        }

    cost_val = _safe_float(estimated_cost_usd, default=None)
    tokens_val = _safe_float(tokens_total, default=None)
    duration_val = _safe_float(total_duration_sec, default=None)
    tools_val = _safe_float(tool_calls, default=None)

    return {
        "costPerAcUsd": round(cost_val / passed_int, 4) if cost_val is not None else None,
        "tokensPerAc": round(tokens_val / passed_int, 1) if tokens_val is not None else None,
        "durationPerAcSec": round(duration_val / passed_int, 2) if duration_val is not None else None,
        "toolCallsPerAc": round(tools_val / passed_int, 2) if tools_val is not None else None,
    }

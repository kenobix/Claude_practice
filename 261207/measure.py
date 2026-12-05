"""Read Codex rollout JSONL and emit local aggregates without log content."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import re
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens",
          "reasoning_output_tokens", "total_tokens")
PR_TIMES = {
    "#19": "2026-12-04T13:58:19+09:00",
    "#21": "2026-12-04T20:57:48+09:00",
    "#26": "2026-12-05T07:57:57+09:00",
}
LABS = {
    "System Verification": r"system[ -]verification|(?:^|/)261201(?:/|$)",
    "MiniLM": r"minilm[ -]lab|(?:^|/)261202(?:/|$)",
    "Optimization": r"optimization[ -]lab|(?:^|/)261205(?:/|$)",
    "GPU Performance": r"gpu[ -]performance[ -]lab|p0[ -](?:recovery|run)|261204-phase3",
    "Automatic Differentiation": r"automatic[ -]differentiation[ -]lab|autodiff|(?:^|/)261206(?:/|$)",
    "Token Efficiency": r"token[ -]efficiency[ -]lab|(?:^|/)261207(?:/|$)",
    "Stream Processing": r"stream[ -]processing[ -]engine|(?:^|/)261208(?:/|$)",
}
USER_TRIGGERS = {"composer", "user"}
OBJECT_FIELDS = ("git", "turn_attribution", "item", "rate_limits", "latest_token_usage_record")
ID_FIELDS = ("id", "turn_id", "root_turn_id", "response_id", "compaction_response_id")


def time(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("Explicit time zone required")
    return result.astimezone(JST)


def safe_label(value, pattern):
    return value if isinstance(value, str) and re.fullmatch(pattern, value) else "unknown"


def label_labs(value):
    return {lab for lab, pattern in LABS.items() if re.search(pattern, value, re.I)}


def session_role(meta):
    source = meta.get("source")
    subagent = source.get("subagent", {}) if isinstance(source, dict) else {}
    if isinstance(subagent, dict) and subagent.get("other") == "guardian":
        return "auto_review"
    if subagent or meta.get("parent_thread_id"):
        return "subagent"
    if source in ("vscode", "cli", "exec"):
        return "parent"
    return "unknown"


def workspace_label(cwd, meta, repo_root):
    path = Path(cwd or meta.get("cwd") or "/")
    main = path.is_relative_to(repo_root)
    worktree = path.parts[:len(repo_root.parts)-1] == repo_root.parts[:-1] and any(
        part.startswith(repo_root.name + "-") for part in path.parts[len(repo_root.parts)-1:len(repo_root.parts)]
    )
    temporary = path.parts[:2] == ("/", "tmp") and path.name != "tmp" and any(
        part.lower().startswith(("claude-practice-", "claude_practice-", "claude-autodiff-"))
        for part in path.parts[2:]
    )
    if main or worktree or temporary:
        return "Claude_practice"
    return "other_workspace" if cwd or meta.get("cwd") else "unknown_workspace"


def usage(record):
    if not isinstance(record, dict):
        return None
    values = tuple(record.get(name) for name in FIELDS)
    if any(type(x) is not int or x < 0 for x in values):
        return None
    inp, cached, out, reasoning, total = values
    if cached > inp or reasoning > out or inp + out != total:
        return None
    return (*values, inp - cached)


def add(table, key, amounts):
    if amounts is not None:
        table[key].update(dict(zip((*FIELDS, "uncached_input_tokens"), amounts)))
        table[key]["responses"] += 1


def prompt_digest(message):
    return hashlib.sha256(message.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def quota_pair(rate, stamp, before):
    windows = {}
    for name, expected_minutes in (("primary", 300), ("secondary", 10080)):
        window = rate.get(name)
        if not isinstance(window, dict):
            return None
        used, minutes, resets = (window.get(key) for key in ("used_percent", "window_minutes", "resets_at"))
        if (type(used) not in (int, float) or not 0 <= used <= 100 or
                type(minutes) is not int or minutes != expected_minutes or
                type(resets) is not int or not before.timestamp() < resets <= 2 ** 32):
            return None
        windows[name] = {"window_minutes": minutes, "remaining_percent": 100 - used,
                         "resets_at_jst": datetime.fromtimestamp(resets, JST).isoformat()}
    return {"time_jst": stamp.isoformat(), **windows}


def read_rollouts(home, before, repo_root, *, quota_since=None, quota_owner=None, prompt_owner=None):
    files = [(kind, file) for kind in ("sessions", "archived_sessions")
             for file in sorted((home / kind).rglob("rollout-*.jsonl")) if not file.is_symlink()]
    diagnostics = Counter()
    by_file = Counter()
    sessions, turns, usage_candidates, rollouts = {}, defaultdict(dict), {}, defaultdict(list)
    compactions, failed_commands = set(), set()
    latest_limits = {}
    latest_paired_event = None
    for kind, file in files:
        with file.open(encoding="utf-8") as stream:
            owner, role, active, local_usage, has_counter = None, "unknown", None, 0, False
            for line in stream:
                try:
                    event = json.loads(line)
                    stamp = time(event["timestamp"])
                    if stamp >= before:
                        continue
                    typ, payload = event["type"], event["payload"]
                    if not isinstance(payload, dict):
                        raise ValueError("Expected object")
                except (ValueError, KeyError, TypeError, AttributeError):
                    diagnostics["invalid_lines"] += 1
                    continue
                if (any(payload.get(key) is not None and not isinstance(payload[key], dict) for key in OBJECT_FIELDS)
                        or any(payload.get(key) is not None and not isinstance(payload[key], str) for key in ID_FIELDS)):
                    diagnostics["unsupported_record_shapes"] += 1
                    continue
                if typ == "session_meta" and owner is None:
                    owner = payload.get("id")
                    if not owner:
                        diagnostics["missing_session_id"] += 1
                        continue
                    role = session_role(payload)
                    sessions[owner] = {"role": role, "workspace": workspace_label(None, payload, repo_root),
                                       "labs": label_labs(str(payload.get("cwd")) + " " +
                                                         str((payload.get("git") or {}).get("branch"))),
                                       "version": safe_label(payload.get("cli_version"), r"[0-9][0-9a-zA-Z.\-]{0,46}"),
                                       "fork": bool(payload.get("forked_from_id"))}
                if not owner:
                    continue
                event_type = payload.get("type") if typ == "event_msg" else None
                if typ == "event_msg" and event_type == "task_started":
                    active = payload.get("turn_id")
                    if not active:
                        continue
                    trigger = (payload.get("turn_attribution") or {}).get("turn_trigger")
                    if trigger is not None and not isinstance(trigger, str):
                        diagnostics["unsupported_record_shapes"] += 1
                        trigger = None
                    turn = turns[owner, active]
                    if stamp < turn.get("started", before):
                        turn.update(root=payload.get("root_turn_id"), started=stamp, trigger=trigger)
                if typ == "turn_context":
                    turn_id = payload.get("turn_id") or active
                    if turn_id:
                        turn = turns[owner, turn_id]
                        turn.update(model=safe_label(payload.get("model"), r"gpt-[a-zA-Z0-9.\-]{1,48}|codex-auto-review"),
                                    effort=safe_label(payload.get("effort"), r"none|minimal|low|medium|high|xhigh|max|ultra"))
                        if payload.get("cwd"):
                            turn["workspace"] = workspace_label(payload["cwd"], {}, repo_root)
                        turn.setdefault("labs", set()).update(label_labs(str(payload.get("cwd", ""))))
                if event_type in ("task_complete", "turn_aborted"):
                    turn_id = payload.get("turn_id") or active
                    if turn_id:
                        turn = turns[owner, turn_id]
                        duration = payload.get("duration_ms")
                        turn.update(finish=stamp, duration_ms=duration if type(duration) is int and duration >= 0 else None,
                                    failed=event_type == "turn_aborted" or bool(payload.get("error")))
                    active = None
                if event_type == "user_message" and active and role == "parent":
                    value = payload.get("message")
                    if isinstance(value, str):
                        turn = turns[owner, active]
                        turn.setdefault("prompt_labs", set()).update(label_labs(value))
                        if owner == prompt_owner:
                            turn.setdefault("prompt_hashes", set()).add((stamp, prompt_digest(value)))
                if event_type == "item_completed":
                    item = payload.get("item") or {}
                    if item.get("type") == "UserMessage" and active and role == "parent":
                        turn = turns[owner, active]
                        if item.get("client_id") or turn.get("trigger") in USER_TRIGGERS or not turn.get("trigger"):
                            content = item.get("content", [])
                            if not isinstance(content, list):
                                diagnostics["unsupported_record_shapes"] += 1
                                continue
                            for part in content:
                                value = part.get("text") if isinstance(part, dict) else None
                                if isinstance(value, str):
                                    turn.setdefault("prompt_labs", set()).update(label_labs(value))
                    if item.get("type") == "CommandExecution" and type(item.get("exit_code")) is int and item["exit_code"] != 0:
                        item_id = item.get("id")
                        if isinstance(item_id, str) and item_id:
                            failed_commands.add(item_id)
                if typ == "compacted":
                    response = payload.get("compaction_response_id")
                    if response and (payload.get("latest_token_usage_record") or {}).get("response_id") == response:
                        compactions.add((owner, response))
                    else:
                        diagnostics["compactions_without_response_id"] += 1
                if event_type == "token_count":
                    has_counter |= bool(payload.get("info"))
                    rate = payload.get("rate_limits") or {}
                    limit_id = safe_label(rate.get("limit_id"), r"codex(?:_[a-z0-9_]{1,35})?")
                    if role == "parent" and limit_id != "unknown":
                        if (limit_id == "codex" and (quota_since is None or stamp >= quota_since)
                                and (quota_owner is None or owner == quota_owner)):
                            paired = quota_pair(rate, stamp, before)
                            if latest_paired_event is None or stamp > latest_paired_event[0]:
                                latest_paired_event = stamp, paired
                            elif stamp == latest_paired_event[0] and paired != latest_paired_event[1]:
                                latest_paired_event = stamp, None
                        for window in ("primary", "secondary"):
                            entry = rate.get(window) or {}
                            if not isinstance(entry, dict):
                                diagnostics["unsupported_record_shapes"] += 1
                                continue
                            used, minutes = entry.get("used_percent"), entry.get("window_minutes")
                            key = (limit_id, window)
                            if (type(used) in (int, float) and used >= 0 and type(minutes) is int and minutes > 0
                                    and (key not in latest_limits or latest_limits[key][0] < stamp)):
                                latest_limits[key] = (stamp, used, minutes)
                if typ != "token_usage_record":
                    continue
                if payload.get("thread_id") != owner:
                    diagnostics["inherited_or_foreign_records"] += 1
                    continue
                response, amount = payload.get("response_id"), usage(payload.get("usage"))
                if not response or amount is None:
                    diagnostics["unusable_usage_records"] += 1
                    continue
                entry = (owner, payload.get("turn_id"), payload.get("root_turn_id"), amount)
                if response in usage_candidates:
                    previous = usage_candidates[response]
                    if previous is None or previous[0] != entry:
                        diagnostics["conflicting_responses"] += 1
                        usage_candidates[response] = None
                    else:
                        diagnostics["duplicate_responses"] += 1
                        usage_candidates[response] = (entry, min(previous[1], stamp))
                else:
                    usage_candidates[response] = (entry, stamp)
                local_usage += 1
            if owner:
                rollouts[owner].append((local_usage, has_counter))
                by_file[kind] += 1
    diagnostics.update({kind + "_files_within_cutoff": by_file[kind] for kind in ("sessions", "archived_sessions")})
    diagnostics["counter_only_sessions"] = sum(
        any(flag for _, flag in rows) and not any(count for count, _ in rows) for rows in rollouts.values())
    diagnostics["sessions_without_usable_response"] = sum(
        not any(count for count, _ in rows) for rows in rollouts.values())
    paired = latest_paired_event[1] if latest_paired_event is not None else None
    return sessions, turns, usage_candidates, compactions, failed_commands, latest_limits, diagnostics, paired


def summarize(home, before, repo_root):
    sessions, turns, usage_rows, compactions, failed_commands, limits, diagnostics, quota = read_rollouts(home, before, repo_root)
    tables = {name: defaultdict(Counter) for name in
              ("daily", "session", "project", "lab", "role", "model_effort", "pr_merge_windows")}
    distinct_turns = {}
    for (owner, turn_id), turn in turns.items():
        priority = (not sessions[owner]["fork"], "started" in turn, "finish" in turn)
        if turn_id in distinct_turns:
            diagnostics["repeated_activity_turns"] += 1
            if priority <= distinct_turns[turn_id][2]:
                continue
        distinct_turns[turn_id] = (owner, turn, priority)
    lab_by_root = {}
    workspace_by_root = {}
    for turn_id, (owner, turn, _) in distinct_turns.items():
        session = sessions[owner]
        if session["role"] == "parent":
            workspace_by_root[turn_id] = turn.get("workspace", session["workspace"])
            lab_by_root[turn_id] = (turn.get("labs") or session["labs"] or turn.get("prompt_labs") or set())
    aliases = {owner: f"S{n:03d}" for n, owner in enumerate(sorted(
        sessions, key=lambda x: hashlib.sha256(x.encode()).digest()), 1)}
    total, identified_compaction = Counter(), Counter()
    anchors = {pr: time(when) for pr, when in PR_TIMES.items()}
    matched_compactions = set()
    used_sessions = set()
    for response, row in usage_rows.items():
        if row is None:
            continue
        (owner, turn_id, root_id, amount), stamp = row
        used_sessions.add(owner)
        session = sessions[owner]
        turn = turns.get((owner, turn_id), {})
        root = root_id or turn.get("root") or turn_id
        labels = lab_by_root.get(root) or turn.get("labs") or session["labs"]
        lab = next(iter(labels)) if len(labels) == 1 else "unassigned_or_mixed"
        workspace = workspace_by_root.get(root, turn.get("workspace", session["workspace"]))
        compaction = (owner, response) in compactions
        if compaction:
            add({"all": identified_compaction}, "all", amount)
            matched_compactions.add((owner, response))
        role = session["role"]
        add({"all": total}, "all", amount)
        keys = {"daily": stamp.date().isoformat(), "session": aliases[owner], "project": workspace,
                "lab": lab if workspace == "Claude_practice" else "outside_project",
                "role": role, "model_effort": f"{role} / {turn.get('model', 'unknown')} / {turn.get('effort', 'unknown')}"}
        for dimension, key in keys.items():
            add(tables[dimension], key, amount)
        if workspace == "Claude_practice":
            for pr, anchor in anchors.items():
                if anchor - timedelta(hours=3) <= stamp < anchor + timedelta(hours=3):
                    add(tables["pr_merge_windows"], pr, amount)

    activity = defaultdict(Counter)
    per_session = defaultdict(Counter)
    for owner, turn, _ in distinct_turns.values():
        role = sessions[owner]["role"]
        for row in (activity[role], per_session[aliases[owner]]):
            if "started" in turn:
                row["starts_observed"] += 1
                if role == "parent" and turn.get("trigger") in USER_TRIGGERS:
                    row["user_initiated_starts_observed"] += 1
            if "finish" in turn:
                row["ends_observed"] += 1
                if turn.get("failed"):
                    row["failed_or_aborted_ends_observed"] += 1
                if turn.get("duration_ms") is not None:
                    row["timed_ends_observed"] += 1
                    row["sum_duration_ms"] += turn["duration_ms"]
    diagnostics["sessions"] = len(sessions)
    diagnostics["sessions_with_usage"] = len(used_sessions)
    diagnostics["fork_sessions"] = sum(s["fork"] for s in sessions.values())
    diagnostics["identified_compaction_records"] = len(compactions)
    diagnostics["compaction_records_without_matching_usage"] = len(compactions - matched_compactions)
    diagnostics["nonzero_command_exits_observed"] = len(failed_commands)
    followups = sum(max(0, row["user_initiated_starts_observed"] - 1) for row in per_session.values())
    return {
        "cutoff_jst_exclusive": before.isoformat(),
        "total_observed": dict(total) or None,
        **{name: {key: dict(row) for key, row in sorted(table.items())} for name, table in tables.items()},
        "session_context": {aliases[owner]: {"role": s["role"], "project": s["workspace"], "rollout_version": s["version"],
                                            "has_observed_usage": owner in used_sessions,
                                            "activity": dict(per_session[aliases[owner]]) or None}
                            for owner, s in sessions.items()},
        "identified_compaction_subset": dict(identified_compaction) or None,
        "activity_by_role": {key: dict(value) for key, value in sorted(activity.items())},
        "subsequent_user_initiated_turns_observed": followups if activity["parent"]["user_initiated_starts_observed"] else None,
        "true_manual_interventions": None,
        "semantic_retries_or_repairs": None,
        "unlogged_auxiliary_model_usage": None,
        "paired_codex_quota": quota,
        "latest_rate_limit_snapshots": {f"{k[0]}/{k[1]}": {"time_jst": v[0].isoformat(), "used_percent": v[1],
                                                              "window_minutes": v[2]} for k, v in limits.items()} or None,
        "diagnostics": dict(diagnostics),
    }


def summarize_run(home, after, before, repo_root, owner, roots):
    """Attribute responses by one parent session and pre-recorded root turns."""
    if not after < before or not roots:
        raise ValueError("Expected an ordered interval and at least one root turn")
    sessions, turns, responses, compactions, _, limits, diagnostics, quota = read_rollouts(
        home, before, repo_root, quota_since=after, quota_owner=owner, prompt_owner=owner
    )
    if sessions.get(owner, {}).get("role") != "parent" or not all(
            after <= turns.get((owner, root), {}).get("started", before) < before
            for root in roots):
        raise ValueError("Selected root turns must start in the nominated parent session and interval")

    total, compact = Counter(), Counter()
    roles, models = defaultdict(Counter), defaultdict(Counter)
    unmatched = Counter()
    fingerprints = []
    for response, row in responses.items():
        if row is None:
            continue
        (thread, turn_id, recorded_root, amount), stamp = row
        if stamp < after:
            continue
        role = sessions[thread]["role"]
        turn = turns.get((thread, turn_id), {})
        inferred_root = turn.get("root") or (turn_id if thread == owner else None)
        if recorded_root and inferred_root and recorded_root != inferred_root:
            if recorded_root in roots or inferred_root in roots:
                unmatched["conflicting_root_links"] += 1
            continue
        if (recorded_root or inferred_root) not in roots:
            if not (recorded_root or inferred_root):
                unmatched["unlinked_responses_in_interval"] += 1
            continue
        if role == "parent" and thread != owner:
            unmatched["foreign_parent_with_selected_root"] += 1
            continue
        fingerprints.append(hashlib.sha256(response.encode("utf-8")).hexdigest())
        add({"all": total}, "all", amount)
        add(roles, role, amount)
        add(models, f"{role} / {turn.get('model', 'unknown')} / {turn.get('effort', 'unknown')}", amount)
        if (thread, response) in compactions:
            add({"all": compact}, "all", amount)

    def metrics(counter):
        if not counter:
            return None
        result = dict(counter)
        result["input_cache_rate"] = (counter["cached_input_tokens"] / counter["input_tokens"]
                                      if counter["input_tokens"] else None)
        return result

    return {
        "start_jst_inclusive": after.isoformat(),
        "end_jst_exclusive": before.isoformat(),
        "interval_seconds": (before - after).total_seconds(),
        "selected_root_count": len(roots),
        "user_prompt_sha256": sorted(
            digest for root in roots for _, digest in turns[owner, root].get("prompt_hashes", ())
        ),
        "response_fingerprints": sorted(fingerprints),
        "total_observed": metrics(total),
        "role": {key: metrics(roles.get(key)) for key in ("parent", "subagent", "auto_review", "unknown")},
        "model_effort": {key: metrics(value) for key, value in sorted(models.items())},
        "identified_compaction_subset": metrics(compact),
        "unlogged_auxiliary_model_usage": None,
        "coverage_confirmed": None,
        "paired_codex_quota": quota,
        "attribution_diagnostics": dict(unmatched),
        "scan_diagnostics": dict(diagnostics),
        "latest_rate_limit_snapshots": {f"{k[0]}/{k[1]}": {"time_jst": v[0].isoformat(), "used_percent": v[1],
                                                         "window_minutes": v[2]} for k, v in limits.items()} or None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--before", type=time, required=True)
    parser.add_argument("--after", type=time)
    parser.add_argument("--run-session")
    parser.add_argument("--root-turn", action="append")
    parser.add_argument("--quota-only", action="store_true", help="emit only the paired Codex observation")
    parser.add_argument("--observed-since", type=time, help="earliest acceptable quota observation (required for --quota-only)")
    parser.add_argument("--quota-session", help="restrict quota observations to this parent session")
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not all((args.home / directory).is_dir() for directory in ("sessions", "archived_sessions")):
        parser.error("expected both rollout directories")
    repo_root = args.repo_root.resolve()
    selected = (args.after, args.run_session, args.root_turn)
    if any(selected) and not all(selected):
        parser.error("--after, --run-session and at least one --root-turn must be supplied together")
    if args.quota_only and any(selected):
        parser.error("--quota-only cannot be combined with a run selection")
    if args.quota_only and (args.observed_since is None or args.observed_since >= args.before):
        parser.error("--quota-only requires --observed-since earlier than --before")
    if not args.quota_only and (args.observed_since is not None or args.quota_session is not None):
        parser.error("--observed-since and --quota-session require --quota-only")
    try:
        if args.quota_only:
            *_, quota = read_rollouts(args.home, args.before, repo_root,
                                      quota_since=args.observed_since, quota_owner=args.quota_session)
            summary = {"cutoff_jst_exclusive": args.before.isoformat(),
                       "observed_since_jst_inclusive": args.observed_since.isoformat(), "paired_codex_quota": quota}
        elif all(selected):
            summary = summarize_run(args.home, args.after, args.before, repo_root,
                                    args.run_session, set(args.root_turn))
        else:
            summary = summarize(args.home, args.before, repo_root)
    except ValueError as error:
        parser.error(str(error))
    # Exclusive creation with a restrictive mode avoids overwriting a log or creating a public report.
    args.output.parent.resolve().relative_to(Path("/tmp"))
    with os.fdopen(os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as output:
        json.dump(summary, output, ensure_ascii=False, indent=2, sort_keys=True)
        output.write("\n")


if __name__ == "__main__":
    main()

import json
from pathlib import Path
import tempfile
import unittest

from measure import prompt_digest, read_rollouts, summarize, summarize_run, time, usage


STAMP = "2026-12-04T15:12:00Z"
BEFORE = time("2026-12-05T02:00:00+09:00")
REPO = Path("/work/Claude_practice")
AMOUNT = dict(input_tokens=40, cached_input_tokens=30, output_tokens=10,
              reasoning_output_tokens=4, total_tokens=50)


def event(kind, **payload):
    return {"timestamp": STAMP, "type": kind, "payload": payload}


def model_response(owner, response, turn, root=None, amount=AMOUNT):
    return event("token_usage_record", thread_id=owner, response_id=response, turn_id=turn,
                 root_turn_id=root or turn, usage=amount, turn_token_usage=AMOUNT, thread_token_usage=AMOUNT)


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        for name in ("sessions", "archived_sessions"):
            (self.home / name).mkdir()

    def write(self, name, rows, archive=False):
        kind = "archived_sessions" if archive else "sessions"
        (self.home / kind / f"rollout-{name}.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_quota_requires_fresh_paired_observation_from_one_event(self):
        end = int(BEFORE.timestamp())
        hour = {"used_percent": 60, "window_minutes": 300, "resets_at": end + 60}
        week = {"used_percent": 94, "window_minutes": 10080, "resets_at": end + 600}
        meta = event("session_meta", id="parent", source="vscode")
        paired = event("event_msg", type="token_count",
                       rate_limits={"limit_id": "codex", "primary": hour, "secondary": week})
        self.write("parent", [meta, paired])
        result = summarize(self.home, BEFORE, REPO)["paired_codex_quota"]
        self.assertEqual(result["primary"]["remaining_percent"], 40)
        self.assertEqual(result["secondary"]["remaining_percent"], 6)
        after_observation = time("2026-12-04T15:12:01Z")
        self.assertIsNone(read_rollouts(self.home, BEFORE, REPO, quota_since=after_observation)[-1])
        self.assertIsNone(summarize(self.home, time("2026-12-05T02:01:00+09:00"), REPO)["paired_codex_quota"])
        partial = event("event_msg", type="token_count", rate_limits={"limit_id": "codex", "primary": hour})
        partial["timestamp"] = "2026-12-04T15:13:00Z"
        self.write("parent", [meta, paired, partial])
        self.assertIsNone(summarize(self.home, BEFORE, REPO)["paired_codex_quota"])
        self.write("parent", [meta, paired])
        self.write("unrelated", [event("session_meta", id="other", source="cli"), partial])
        pair = read_rollouts(self.home, BEFORE, REPO, quota_since=time(STAMP), quota_owner="parent")[-1]
        self.assertEqual(pair["secondary"]["remaining_percent"], 6)

    def test_deduplicate_archive_fork_and_cumulative_usage(self):
        started = event("event_msg", type="task_started", turn_id="p",
                        turn_attribution={"turn_trigger": "composer"})
        shared = model_response("parent", "r1", "p")
        failed_command = event("event_msg", type="item_completed",
                               item={"type": "CommandExecution", "id": "cmd", "exit_code": 1})
        base = [event("session_meta", id="parent", source="vscode", cwd=str(REPO)),
                started, failed_command,
                event("turn_context", turn_id="p", cwd=str(REPO / "261202"), model="gpt-test", effort="high"),
                shared, event("event_msg", type="token_count",
                              info={"last_token_usage": AMOUNT, "total_token_usage": AMOUNT})]
        self.write("parent", base)
        self.write("copied", base, archive=True)
        self.write("fork", [event("session_meta", id="child", source={"subagent": {"thread_spawn": {}}},
                                  parent_thread_id="parent", forked_from_id="parent"),
                            started, failed_command, shared, model_response("child", "r2", "c", root="p")])
        self.write("parent-fork", [event("session_meta", id="bad", source="vscode",
                                         cwd="/somewhere/else", forked_from_id="parent"),
                                   started, event("turn_context", turn_id="p", cwd="/somewhere/else")])
        result = summarize(self.home, BEFORE, REPO)
        total = result["total_observed"]
        self.assertEqual((total["total_tokens"], total["cached_input_tokens"],
                          total["uncached_input_tokens"], total["reasoning_output_tokens"]), (100, 60, 20, 8))
        self.assertEqual(result["diagnostics"]["duplicate_responses"], 1)
        self.assertEqual(result["diagnostics"]["inherited_or_foreign_records"], 1)
        self.assertEqual(result["diagnostics"]["repeated_activity_turns"], 2)
        self.assertEqual(result["diagnostics"]["nonzero_command_exits_observed"], 1)
        self.assertEqual(result["lab"]["MiniLM"]["responses"], 2)
        self.assertEqual(result["project"]["Claude_practice"]["responses"], 2)
        self.assertEqual(result["daily"]["2026-12-05"]["responses"], 2)
        self.assertNotIn("child", result["activity_by_role"])

    def test_guardian_compaction_is_subset_and_unavailable_usage_stays_missing(self):
        response = model_response("guardian", "r1", "g")
        self.write("g", [event("session_meta", id="guardian", source={"subagent": {"other": "guardian"}}),
                         event("turn_context", turn_id="g", model="codex-auto-review", effort="low"),
                         response, event("compacted", compaction_response_id="r1",
                                         latest_token_usage_record=response["payload"]),
                         event("compacted"), {**model_response("guardian", "future", "g"),
                                               "timestamp": "2026-12-05T00:00:00Z"}])
        self.write("old", [event("session_meta", id="legacy", source="cli"),
                           event("event_msg", type="token_count", info={"total_token_usage": AMOUNT})])
        result = summarize(self.home, BEFORE, REPO)
        self.assertEqual(result["total_observed"]["total_tokens"], 50)
        self.assertEqual(result["identified_compaction_subset"]["total_tokens"], 50)
        self.assertIn("auto_review / codex-auto-review / low", result["model_effort"])
        self.assertEqual(result["diagnostics"]["compactions_without_response_id"], 1)
        self.assertEqual(result["diagnostics"]["counter_only_sessions"], 1)
        self.assertIsNone(result["semantic_retries_or_repairs"])

    def test_unknown_item_shape_does_not_discard_later_usage(self):
        self.write("future-format", [event("session_meta", id="a", source="cli"),
                                     event("event_msg", type="item_completed", item=[1]),
                                     event("event_msg", type="task_started", turn_id="t",
                                           turn_attribution={"turn_trigger": []}),
                                     event("event_msg", type="item_completed",
                                           item={"type": "UserMessage", "content": []}),
                                     model_response("a", "known", "t")])
        result = summarize(self.home, BEFORE, REPO)
        self.assertEqual(result["diagnostics"]["unsupported_record_shapes"], 2)
        self.assertEqual(result["total_observed"]["total_tokens"], 50)

    def test_inconsistent_totals_and_conflicting_responses_are_excluded(self):
        self.assertIsNone(usage({**AMOUNT, "reasoning_output_tokens": 11}))
        self.write("a", [event("session_meta", id="a", source="cli"),
                         model_response("a", "conflict", "t"),
                         model_response("a", "bad", "t", amount={**AMOUNT, "total_tokens": 49})])
        self.write("b", [event("session_meta", id="b", source="cli"),
                         model_response("b", "conflict", "t")])
        result = summarize(self.home, BEFORE, REPO)
        self.assertIsNone(result["total_observed"])
        self.assertEqual(result["diagnostics"]["conflicting_responses"], 1)
        self.assertEqual(result["diagnostics"]["unusable_usage_records"], 1)

    def test_run_scope_requires_owned_root_and_deduplicates_without_borrowing_usage(self):
        parent = [event("session_meta", id="parent", source="vscode"),
                  event("event_msg", type="task_started", turn_id="p"),
                  event("event_msg", type="user_message", message="fixture\r\ninstruction"),
                  model_response("parent", "base", "p"),
                  model_response("parent", "other-turn", "outside")]
        self.write("parent", parent)
        later_start = {**parent[1], "timestamp": "2026-12-04T15:13:00Z"}
        self.write("archive-copy", [*parent, later_start], archive=True)
        self.write("guardian", [
            event("session_meta", id="judge", source={"subagent": {"other": "guardian"}}),
            event("event_msg", type="task_started", turn_id="g", root_turn_id="p"),
            model_response("judge", "judge-response", "g", root="p"),
            {**model_response("judge", "before-interval", "g", root="p"),
             "timestamp": "2026-12-04T15:11:59Z"},
        ])
        self.write("other", [event("session_meta", id="other", source="vscode"),
                             model_response("other", "copied-turn", "p")])
        self.write("child", [
            event("session_meta", id="child", source={"subagent": "spawn"}),
            event("event_msg", type="task_started", turn_id="c", root_turn_id="outside"),
            model_response("child", "conflicting-link", "c", root="p"),
        ])
        start = time(STAMP)
        result = summarize_run(self.home, start, BEFORE, REPO, "parent", {"p"})
        self.assertEqual(result["total_observed"]["total_tokens"], 100)
        self.assertEqual(result["user_prompt_sha256"], [prompt_digest("fixture\ninstruction")])
        self.assertEqual(result["total_observed"]["input_cache_rate"], 0.75)
        self.assertEqual(result["role"]["auto_review"]["total_tokens"], 50)
        self.assertIsNone(result["role"]["subagent"])
        self.assertIsNone(result["coverage_confirmed"])
        self.assertEqual(result["attribution_diagnostics"],
                         {"conflicting_root_links": 1, "foreign_parent_with_selected_root": 1})
        with self.assertRaisesRegex(ValueError, "nominated parent session"):
            summarize_run(self.home, start, BEFORE, REPO, "other", {"p"})
        repeated_prompt = {**parent[2], "timestamp": "2026-12-04T15:12:01Z"}
        self.write("parent", [*parent, repeated_prompt])
        self.assertEqual(summarize_run(self.home, start, BEFORE, REPO, "parent", {"p"})["user_prompt_sha256"],
                         [prompt_digest("fixture\ninstruction")] * 2)


if __name__ == "__main__":
    unittest.main()

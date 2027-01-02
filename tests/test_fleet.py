"""Offline integration tests for the public report and guarded workflow upgrades."""
from __future__ import annotations

import base64
import contextlib
import importlib.util
import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "github-fork-autosync" / "scripts" / "fork_autosync.py"
spec = importlib.util.spec_from_file_location("autosync", SCRIPT)
autosync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(autosync)


def ago(hours):
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


def run(run_id, hours=2, conclusion="success", event="schedule"):
    return dict(id=run_id, created_at=ago(hours), event=event, conclusion=conclusion,
                status="completed" if conclusion else "in_progress")


class FleetTests(unittest.TestCase):
    def setUp(self):
        self.current = autosync.render_workflow("acme/widget", "release/main", False, 1234, True)
        self.old = self.current.replace(autosync.SKILL_VERSION, "2.6.0")
        self.files = {"widget": self.old}
        self.branch = "release/main"
        self.parent = dict(full_name="acme/widget", default_branch=self.branch, pushed_at=ago(2),
                           archived=False, disabled=False, private=False)
        self.fork = dict(fork=True, default_branch=self.branch, permissions={"push": True}, private=False)
        self.runs = [run(100)]
        self.state = "active"
        self.puts = []
        self.paths = []
        self.login = "me"
        self.after_put = self.current
        self.conflict = False

    def repos(self, endpoint):
        self.endpoint = endpoint
        return [dict(self.fork, full_name=f"me/{name}", name=name) for name in self.files] + [
            dict(self.fork, full_name="me/unrelated", fork=False),
            dict(self.fork, full_name="other/foreign"),
        ]

    def request(self, path, method="GET", payload=None):
        self.paths.append(path)
        if path == "user":
            return {"login": self.login}
        repo = path.split("/")[2]
        prefix = f"repos/me/{repo}"
        workflow = f"{prefix}/contents/.github/workflows/sync-upstream.yml"
        if method == "PUT":
            self.assertEqual(path, workflow)
            self.puts.append(payload)
            if self.conflict:
                raise RuntimeError("HTTP 409")
            return {"commit": {"sha": "a" * 40}}
        self.assertEqual(method, "GET")
        if path == prefix:
            return dict(self.fork, full_name=f"me/{repo}", parent=self.parent)
        if path.startswith(workflow + "?ref="):
            ref = path.split("?ref=")[1]
            self.assertIn(ref, ("release%2Fmain", "a" * 40))
            content = self.files[repo] if ref == "release%2Fmain" else self.after_put
            if isinstance(content, Exception):
                raise content
            return {"sha": "b" * 40, "content": base64.b64encode(content.encode()).decode()}
        actions = f"{prefix}/actions/workflows/sync-upstream.yml"
        if path == actions:
            return {"state": self.state}
        self.assertEqual(path, actions + "/runs?branch=release%2Fmain&per_page=30")
        return {"workflow_runs": self.runs}

    def cli(self, *args):
        output, err = io.StringIO(), io.StringIO()
        with mock.patch.object(autosync, "gh_api_paginated", side_effect=self.repos), \
             mock.patch.object(autosync, "gh_api_json", side_effect=self.request), \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(err):
            code = autosync.main([*args, "--owner", "me", "--json"])
        return code, json.loads(output.getvalue() or "[]")

    def test_public_report_never_uses_user_api_or_reads_private_forks(self):
        self.fork["private"] = True
        self.assertEqual(self.cli("audit", "--public-only"), (0, []))
        self.assertEqual(self.endpoint, "users/me/repos?type=owner&per_page=100")
        self.assertEqual(self.paths, [])

    def test_new_run_does_not_hide_last_failure(self):
        self.runs = [run(5, event="push"), run(4, conclusion=None), run(3, 3, "failure"), run(2, 5)]
        code, rows = self.cli("audit", "--public-only")
        self.assertEqual(code, 1)
        self.assertEqual(rows[0]["sync"], "failed")
        self.assertTrue(rows[0]["running"])
        self.assertTrue(rows[0]["run_url"].endswith("/runs/3"))
        self.assertEqual(rows[0]["last_success"], self.runs[-1]["created_at"])
        self.assertNotIn("user", self.paths)
        self.assertFalse(self.puts)

    def test_run_age_state_and_activity_are_independent(self):
        for runs, state, sync, code in (
            ([run(1, 49)], "active", "stale", 1),
            ([], "active", "never", 1),
            ([run(2)], "disabled_inactivity", "disabled", 1),
            ([run(3, conclusion=None)], "active", "running", 0),
            ([run(4, event="workflow_dispatch")], "active", "ok", 0),
        ):
            with self.subTest(sync=sync):
                self.runs, self.state = runs, state
                self.parent["pushed_at"] = ago(181 * 24)
                result, rows = self.cli("audit")
                self.assertEqual((result, rows[0]["sync"], rows[0]["activity"]), (code, sync, "quiet"))
        self.parent["archived"] = True
        code, rows = self.cli("audit")
        self.assertEqual((code, rows[0]["activity"]), (0, "archived"))

    def test_only_missing_is_filtered_out(self):
        self.files.update(missing=RuntimeError("HTTP 404"), broken=RuntimeError("HTTP 503"))
        code, rows = self.cli("audit", "--only-with-workflow")
        self.assertEqual(code, 1)
        self.assertEqual([row["status"] for row in rows], ["query_error", "outdated"])

    def test_preview_then_upgrade_preserves_all_settings_and_pins_blob(self):
        code, rows = self.cli("upgrade")
        self.assertEqual((code, rows[0]["plan"]), (0, "ready"))
        self.assertFalse(self.puts)
        code, rows = self.cli("upgrade", "--apply", "--repos", "ME/Widget")
        self.assertEqual((code, rows[0]["plan"]), (0, "updated"))
        self.assertEqual(len(self.puts), 1)
        payload = self.puts[0]
        self.assertEqual(payload["branch"], self.branch)
        self.assertEqual(payload["sha"], "b" * 40)
        self.assertEqual(base64.b64decode(payload["content"]).decode(), self.current)
        self.assertIn("ref=" + "a" * 40, self.paths[-1])

    def test_unknown_custom_newer_mismatched_or_missing_are_not_overwritten(self):
        self.files = {
            "custom": self.old.replace("17 3 * * *", "55 8 * * *"),
            "comment": self.old.replace("MAX_RELEASE_BYTES: 1234", "MAX_RELEASE_BYTES: 1234 # custom"),
            "newer": self.old.replace("2.6.0", "9.0.0"),
            "unknown": self.old.replace("2.6.0", "2.3.0"),
            "wrong": self.old.replace("acme/widget", "other/widget"),
            "missing": RuntimeError("HTTP 404"), "current": self.current,
        }
        code, rows = self.cli("upgrade", "--apply")
        self.assertEqual(code, 0)
        self.assertEqual(len(rows), len(self.files))
        self.assertTrue(all(row["plan"] == "skipped" for row in rows))
        self.assertFalse(self.puts)

    def test_scope_is_checked_before_any_writes(self):
        self.assertEqual(self.cli("upgrade", "--repos", "widget,typo", "--apply")[0], 2)
        self.assertEqual(self.cli("upgrade", "--ignore", "widget", "--apply"), (0, []))
        self.login = "someone-else"
        self.assertEqual(self.cli("upgrade", "--apply")[0], 2)
        self.assertFalse(self.puts)

    def test_conflict_and_unverified_commit_never_retry_put(self):
        for conflict, plan in ((True, "failed"), (False, "unverified")):
            with self.subTest(plan=plan):
                self.puts.clear()
                self.conflict, self.after_put = conflict, self.old
                code, rows = self.cli("upgrade", "--apply")
                self.assertEqual((code, rows[0]["plan"]), (1, plan))
                self.assertEqual(len(self.puts), 1)

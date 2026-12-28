from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "fork_autosync.py"
SPEC = importlib.util.spec_from_file_location("fork_autosync", MODULE_PATH)
assert SPEC and SPEC.loader
fork_autosync = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fork_autosync)


class RenderTests(unittest.TestCase):
    def test_render_replaces_both_values(self) -> None:
        rendered = fork_autosync.render_workflow("acme/widget", "release/main")
        self.assertIn('UPSTREAM: "acme/widget"', rendered)
        self.assertIn('DEFAULT_BRANCH: "release/main"', rendered)
        self.assertIn('INCLUDE_PRERELEASES: "true"', rendered)
        self.assertIn("# Upstream-URL: https://github.com/acme/widget", rendered)
        self.assertNotIn("__UPSTREAM_URL__", rendered)
        self.assertNotIn("<OWNER>/<REPO>", rendered)
        self.assertNotIn("<DEFAULT_BRANCH>", rendered)
        self.assertNotIn("<INCLUDE_PRERELEASES>", rendered)

    def test_render_can_select_stable_releases_only(self) -> None:
        rendered = fork_autosync.render_workflow("acme/widget", "main", include_prereleases=False)
        self.assertIn('INCLUDE_PRERELEASES: "false"', rendered)

    def test_render_quotes_yaml_special_branch_names(self) -> None:
        rendered = fork_autosync.render_workflow("acme/widget", "!hotfix")
        self.assertIn('DEFAULT_BRANCH: "!hotfix"', rendered)

    def test_render_rejects_bad_upstream(self) -> None:
        for value in ("acme", "acme/", "/widget", "acme/../widget", "acme/wi dget"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                fork_autosync.render_workflow(value, "main")

    def test_render_rejects_bad_branch(self) -> None:
        for value in (
            "",
            "a b",
            "main~1",
            "bad:name",
            "-main",
            "feature..oops",
            "bad.lock",
            "a//b",
            "feature/.hidden",
            "feature/@{",
            "${{github.repository}}",
            "${{secrets.GITHUB_TOKEN}}",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                fork_autosync.render_workflow("acme/widget", value)


class InstallTests(unittest.TestCase):
    def test_install_writes_lf_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            code = fork_autosync.main(
                ["install", "--repo", str(repo), "--upstream", "acme/widget", "--branch", "main"]
            )
            self.assertEqual(code, 0)
            destination = repo / fork_autosync.WORKFLOW_RELATIVE_PATH
            data = destination.read_bytes()
            self.assertNotIn(b"\r\n", data)
            self.assertIn(b'UPSTREAM: "acme/widget"', data)

    def test_install_requires_force_for_different_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            destination = repo / fork_autosync.WORKFLOW_RELATIVE_PATH
            destination.parent.mkdir(parents=True)
            destination.write_text("custom", encoding="utf-8")
            code = fork_autosync.main(
                ["install", "--repo", str(repo), "--upstream", "acme/widget"]
            )
            self.assertEqual(code, 2)
            self.assertEqual(destination.read_text(encoding="utf-8"), "custom")
            code = fork_autosync.main(
                ["install", "--repo", str(repo), "--upstream", "acme/widget", "--force"]
            )
            self.assertEqual(code, 0)
            self.assertIn('UPSTREAM: "acme/widget"', destination.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

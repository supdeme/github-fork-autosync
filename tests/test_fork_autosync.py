from __future__ import annotations

import base64
import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "github-fork-autosync"
MODULE_PATH = SKILL / "scripts" / "fork_autosync.py"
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
        self.assertIn("MAX_RELEASE_BYTES: 0", rendered)
        self.assertIn(f"# github-fork-autosync-version: {fork_autosync.SKILL_VERSION}", rendered)
        self.assertIn(f'AUTOSYNC_VERSION: "{fork_autosync.SKILL_VERSION}"', rendered)
        self.assertIn("# Upstream-URL: https://github.com/acme/widget", rendered)
        self.assertNotIn("__UPSTREAM_URL__", rendered)
        self.assertNotIn("<OWNER>/<REPO>", rendered)
        self.assertNotIn("<DEFAULT_BRANCH>", rendered)
        self.assertNotIn("<INCLUDE_PRERELEASES>", rendered)
        self.assertNotIn("<MAX_RELEASE_BYTES>", rendered)
        self.assertNotIn("__VERSION__", rendered)
        self.assertEqual(
            fork_autosync.parse_workflow_settings(rendered),
            {
                "version": fork_autosync.SKILL_VERSION,
                "runtime_version": fork_autosync.SKILL_VERSION,
                "upstream": "acme/widget",
                "branch": "release/main",
                "include_prereleases": "true",
                "keep_draft": "false",
                "max_release_bytes": "0",
                "upstream_url": "https://github.com/acme/widget",
            },
        )

    def test_render_can_select_stable_releases_only(self) -> None:
        rendered = fork_autosync.render_workflow(
            "acme/widget", "main", include_prereleases=False, max_release_bytes=1024
        )
        self.assertIn('INCLUDE_PRERELEASES: "false"', rendered)
        self.assertIn("MAX_RELEASE_BYTES: 1024", rendered)

    def test_render_rejects_negative_release_limit(self) -> None:
        with self.assertRaises(ValueError):
            fork_autosync.render_workflow("acme/widget", "main", max_release_bytes=-1)

    def test_version_flag(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as raised:
            fork_autosync.main(["--version"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn(fork_autosync.SKILL_VERSION, output.getvalue())

    def test_render_quotes_yaml_special_branch_names(self) -> None:
        for branch in ("!hotfix", "fix/issue#25", 'patch/a"b', "fix/isn't"):
            with self.subTest(branch=branch):
                rendered = fork_autosync.render_workflow("acme/widget", branch)
                self.assertEqual(fork_autosync.parse_workflow_settings(rendered)["branch"], branch)

    def test_keep_draft_can_be_combined_with_stable_only(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "sync.yml"
            args = ["render", "--upstream", "acme/widget", "--stable-only", "--keep-draft",
                    "--output", str(output)]
            self.assertEqual(fork_autosync.main(args), 0)
            config = fork_autosync.parse_workflow_settings(output.read_text(encoding="utf-8"))
            self.assertEqual(config["include_prereleases"], "false")
            self.assertEqual(config["keep_draft"], "true")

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
    def test_standalone_skill_and_repository_cli_render_the_same_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = shutil.copytree(SKILL, Path(temp) / "installed")
            args = ["render", "--upstream", "acme/widget", "--keep-draft"]
            def render(base):
                return subprocess.check_output(
                    [sys.executable, "-I", str(base / "scripts/fork_autosync.py"), *args], cwd=temp
                )
            self.assertEqual(render(folder), render(ROOT))
            self.assertEqual((folder / "LICENSE").read_text(encoding="utf-8"), (ROOT / "LICENSE").read_text(encoding="utf-8"))

    def test_upgrading_pre_draft_template_keeps_existing_stable_policy(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / fork_autosync.WORKFLOW_RELATIVE_PATH
            file.parent.mkdir(parents=True)
            file.write_text(
                '# github-fork-autosync-version: 2.4.0\n'
                '      DEFAULT_BRANCH: "trunk"\n'
                '      MAX_RELEASE_BYTES: 512\n'
                '      INCLUDE_PRERELEASES: "false"  # stable\n'
                '      AUTOSYNC_VERSION: "2.4.0"\n', encoding="utf-8")
            code = fork_autosync.main(["install", "--repo", temp, "--upstream", "acme/widget",
                                       "--force", "--skip-git-check"])
            self.assertEqual(code, 0)
            self.assertEqual(file.read_text(encoding="utf-8"),
                             fork_autosync.render_workflow("acme/widget", "trunk", False, 512, False))

    def test_upgrade_retains_existing_policy_until_explicitly_changed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / fork_autosync.WORKFLOW_RELATIVE_PATH
            args = ["install", "--repo", temp, "--upstream", "acme/widget", "--skip-git-check"]
            original = fork_autosync.render_workflow("acme/widget", "release/#2", False, 1024, True)
            previous = original.replace(fork_autosync.SKILL_VERSION, "2.5.0")
            file.parent.mkdir(parents=True)
            for command in [args + ["--force"], ["render", "--upstream", "acme/widget", "--output", str(file)]]:
                with self.subTest(command=command[0]):
                    file.write_text(previous, encoding="utf-8")
                    self.assertEqual(fork_autosync.main(command), 0)
                    self.assertEqual(file.read_text(encoding="utf-8"), original)
            self.assertEqual(fork_autosync.main(args + [
                "--force", "--publish", "--include-prereleases", "--max-release-bytes", "0", "--branch", "main"
            ]), 0)
            self.assertEqual(file.read_text(encoding="utf-8"), fork_autosync.render_workflow("acme/widget", "main"))

    def test_upgrade_rejects_ambiguous_release_policy_without_modifying_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / fork_autosync.WORKFLOW_RELATIVE_PATH
            file.parent.mkdir(parents=True)
            original = fork_autosync.render_workflow("acme/widget", "main", keep_draft=True)
            for change in ["", 'KEEP_DRAFT: "true" extra', 'KEEP_DRAFT: "false"\n      KEEP_DRAFT: "true"']:
                with self.subTest(change=change):
                    broken = original.replace('KEEP_DRAFT: "true"', change)
                    file.write_text(broken, encoding="utf-8")
                    code = fork_autosync.main(["install", "--repo", temp, "--upstream", "acme/widget",
                                               "--force", "--skip-git-check"])
                    self.assertEqual(code, 2)
                    self.assertEqual(file.read_text(encoding="utf-8"), broken)

    def test_install_writes_lf_workflow(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            code = fork_autosync.main(
                [
                    "install",
                    "--repo",
                    str(repo),
                    "--upstream",
                    "acme/widget",
                    "--branch",
                    "main",
                    "--skip-git-check",
                    "--keep-draft",
                ]
            )
            self.assertEqual(code, 0)
            destination = repo / fork_autosync.WORKFLOW_RELATIVE_PATH
            data = destination.read_bytes()
            self.assertNotIn(b"\r\n", data)
            self.assertIn(b'UPSTREAM: "acme/widget"', data)
            self.assertIn(b'KEEP_DRAFT: "true"', data)

    def test_install_requires_force_for_different_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            destination = repo / fork_autosync.WORKFLOW_RELATIVE_PATH
            destination.parent.mkdir(parents=True)
            destination.write_text("custom", encoding="utf-8")
            code = fork_autosync.main(
                ["install", "--repo", str(repo), "--upstream", "acme/widget", "--skip-git-check"]
            )
            self.assertEqual(code, 2)
            self.assertEqual(destination.read_text(encoding="utf-8"), "custom")
            code = fork_autosync.main(
                [
                    "install",
                    "--repo",
                    str(repo),
                    "--upstream",
                    "acme/widget",
                    "--force",
                    "--skip-git-check",
                ]
            )
            self.assertEqual(code, 0)
            self.assertIn('UPSTREAM: "acme/widget"', destination.read_text(encoding="utf-8"))

    def test_install_rejects_non_git_directory_without_override(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            code = fork_autosync.main(["install", "--repo", str(repo), "--upstream", "acme/widget"])
            self.assertEqual(code, 2)
            self.assertFalse((repo / fork_autosync.WORKFLOW_RELATIVE_PATH).exists())

    def test_install_reads_current_git_branch(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = fork_autosync.main(["install", "--repo", str(repo), "--upstream", "acme/widget"])
            self.assertEqual(code, 0)
            self.assertIn("当前 Git 分支：main", output.getvalue())


class CheckUpdatesTests(unittest.TestCase):
    def inspect(self, text, parent):
        repo = {"name": "widget", "full_name": "me/widget", "fork": True, "default_branch": "main"}
        def get(path):
            if path == "user":
                return {"login": "me"}
            if path == "repos/me/widget/contents/.github/workflows/sync-upstream.yml?ref=main":
                return {"content": base64.b64encode(text.encode()).decode()}
            self.assertEqual(path, "repos/me/widget")
            if isinstance(parent, Exception):
                raise parent
            return {"parent": parent}
        output = io.StringIO()
        with mock.patch.object(fork_autosync, "gh_api_json", side_effect=get), \
             mock.patch.object(fork_autosync, "gh_api_paginated", return_value=[repo]), \
             contextlib.redirect_stdout(output):
            code = fork_autosync.main(["check-updates", "--owner", "me", "--verify-config", "--json"])
        return code, json.loads(output.getvalue())[0]

    def test_parent_failure_is_not_config_drift_or_success(self) -> None:
        text = fork_autosync.render_workflow("acme/widget", "main")
        for parent in (None, RuntimeError("HTTP 503")):
            with self.subTest(parent=parent):
                code, row = self.inspect(text, parent)
                self.assertEqual((code, row["status"]), (1, "query_error"))

    def test_config_check_detects_header_only_upgrades_even_for_newer_version(self) -> None:
        text = fork_autosync.render_workflow("acme/widget", "main")
        parent = {"full_name": "acme/widget", "default_branch": "main"}
        self.assertEqual(self.inspect(text, parent)[0], 0)
        for version in (fork_autosync.SKILL_VERSION, "99.1.0"):
            stale = text.replace(fork_autosync.SKILL_VERSION, version).replace(
                f'AUTOSYNC_VERSION: "{version}"', 'AUTOSYNC_VERSION: "2.4.0"')
            code, row = self.inspect(stale, parent)
            self.assertEqual((code, row["status"]), (1, "config_drift"))
            self.assertIn("AUTOSYNC_VERSION", " ".join(row["config_issues"]))


class ReleaseMigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.upstream_release = {"tag_name": "v1.2.3", "name": "Widget 1.2.3"}
        self.upstream_assets = [
            {"name": "widget.zip", "size": 10, "digest": "sha256:aa", "state": "uploaded"}
        ]
        self.target_assets = [
            {"name": "widget.zip", "size": 10, "digest": "sha256:aa", "state": "uploaded"},
            {"name": "fork-autosync-manifest.json", "size": 2, "state": "uploaded"},
        ]

    def target_release(self, title: str = "widget v1.2.3 (mirror)") -> dict:
        return {
            "tag_name": "v1.2.3",
            "name": title,
            "draft": False,
            "body": "Mirror of acme/widget release v1.2.3.",
        }

    def migrate(self, release: dict, target_assets: list[dict] | None = None) -> str:
        return fork_autosync.validate_legacy_release_migration(
            release,
            self.upstream_release,
            self.target_assets if target_assets is None else target_assets,
            self.upstream_assets,
            "me/widget",
            "acme/widget",
            "v1.2.3",
        )

    def test_accepts_known_legacy_titles_and_preserves_manifest_exception(self) -> None:
        for title in ("widget v1.2.3 (mirror)", "Widget 1.2.3（镜像备份）"):
            with self.subTest(title=title):
                self.assertEqual(self.migrate(self.target_release(title)), "widget v1.2.3（自动镜像备份）")

    def test_rejects_unrecognized_title_or_missing_source_body(self) -> None:
        with self.assertRaises(ValueError):
            self.migrate(self.target_release("手工发布"))
        release = self.target_release()
        release["body"] = "手工说明"
        with self.assertRaises(ValueError):
            self.migrate(release)

    def test_rejects_missing_mismatched_or_extra_assets(self) -> None:
        with self.assertRaises(ValueError):
            self.migrate(self.target_release(), target_assets=[])
        wrong_size = [dict(self.target_assets[0], size=9), self.target_assets[1]]
        with self.assertRaises(ValueError):
            self.migrate(self.target_release(), wrong_size)
        wrong_digest = [dict(self.target_assets[0], digest="sha256:bb"), self.target_assets[1]]
        with self.assertRaises(ValueError):
            self.migrate(self.target_release(), wrong_digest)
        extra = [*self.target_assets, {"name": "extra.bin", "size": 1, "state": "uploaded"}]
        with self.assertRaises(ValueError):
            self.migrate(self.target_release(), extra)

    def test_rejects_draft_or_already_canonical_release(self) -> None:
        release = self.target_release()
        release["draft"] = True
        with self.assertRaises(ValueError):
            self.migrate(release)
        with self.assertRaises(ValueError):
            self.migrate(self.target_release("widget v1.2.3（自动镜像备份）"))


class ReleaseMigrationCommandTests(unittest.TestCase):
    def fixtures(self):
        target = {
            "id": 901,
            "tag_name": "v1.2.3",
            "name": "widget v1.2.3 (mirror)",
            "draft": False,
            "body": "Mirror of acme/widget release v1.2.3.",
        }
        upstream = {"id": 902, "tag_name": "v1.2.3", "name": "Widget 1.2.3"}
        upstream_assets = [
            {"name": "widget.zip", "size": 10, "digest": "sha256:aa", "state": "uploaded"}
        ]
        target_assets = [
            {"name": "widget.zip", "size": 10, "digest": "sha256:aa", "state": "uploaded"}
        ]
        return target, upstream, target_assets, upstream_assets

    def test_migration_is_dry_run_until_apply(self) -> None:
        target, upstream, target_assets, upstream_assets = self.fixtures()
        calls: list[tuple[str, str, dict | None]] = []

        def fake_json(endpoint: str, method: str = "GET", payload: dict | None = None) -> dict:
            calls.append((method, endpoint, payload))
            if endpoint == "repos/me/widget":
                return {"parent": {"full_name": "acme/widget"}}
            if endpoint == "repos/me/widget/releases/tags/v1.2.3":
                return target
            if endpoint == "repos/acme/widget/releases/tags/v1.2.3":
                return upstream
            if method == "PATCH" and endpoint == "repos/me/widget/releases/901":
                return dict(target, name="widget v1.2.3（自动镜像备份）")
            raise AssertionError((method, endpoint))

        def fake_pages(endpoint: str) -> list[dict]:
            return target_assets if endpoint.startswith("repos/me/widget/") else upstream_assets

        output = io.StringIO()
        with mock.patch.object(fork_autosync, "gh_api_json", side_effect=fake_json):
            with mock.patch.object(fork_autosync, "gh_api_paginated", side_effect=fake_pages):
                with contextlib.redirect_stdout(output):
                    code = fork_autosync.main(
                        ["migrate-release-title", "--repo", "me/widget", "--tag", "v1.2.3"]
                    )
        self.assertEqual(code, 0)
        self.assertFalse(any(method == "PATCH" for method, _, _ in calls))
        self.assertIn("dry-run", output.getvalue())

        calls.clear()
        with mock.patch.object(fork_autosync, "gh_api_json", side_effect=fake_json):
            with mock.patch.object(fork_autosync, "gh_api_paginated", side_effect=fake_pages):
                with contextlib.redirect_stdout(io.StringIO()):
                    code = fork_autosync.main(
                        [
                            "migrate-release-title",
                            "--repo",
                            "me/widget",
                            "--tag",
                            "v1.2.3",
                            "--apply",
                        ]
                    )
        self.assertEqual(code, 0)
        patches = [(endpoint, payload) for method, endpoint, payload in calls if method == "PATCH"]
        self.assertEqual(
            patches,
            [("repos/me/widget/releases/901", {"name": "widget v1.2.3（自动镜像备份）"})],
        )


if __name__ == "__main__":
    unittest.main()

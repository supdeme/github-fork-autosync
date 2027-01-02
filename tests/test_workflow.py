from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import tempfile
import textwrap
import types
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / "skills" / "github-fork-autosync" / "references" / "sync-upstream.yml"


def workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def embedded_python() -> str:
    lines = workflow_text().splitlines()
    marker = "          python3 - <<'PY'"
    start = lines.index(marker)
    end = lines.index("          PY", start)
    code = []
    for line in lines[start + 1 : end]:
        if not line:
            code.append("")
        elif line.startswith("          "):
            code.append(line[10:])
        else:
            raise AssertionError(f"Python 代码缩进不足：{line!r}")
    return "\n".join(code) + "\n"


def load_mirror_module() -> types.ModuleType:
    module = types.ModuleType("mirror_release_under_test")
    module.__file__ = "embedded-mirror.py"
    with mock.patch.dict(
        os.environ,
        {
            "UPSTREAM": "upstream/demo",
            "TARGET_REPOSITORY": "me/demo",
            "DEFAULT_BRANCH": "main",
            "INCLUDE_PRERELEASES": "true",
            "MAX_RELEASE_BYTES": "0",
            "AUTOSYNC_VERSION": "2.5.0",
        },
        clear=False,
    ):
        exec(compile(embedded_python(), module.__file__, "exec"), module.__dict__)
    return module


class WorkflowStructureTests(unittest.TestCase):
    def test_embedded_python_compiles(self) -> None:
        compile(embedded_python(), "embedded-mirror.py", "exec")

    def test_only_configuration_placeholders_are_used(self) -> None:
        text = workflow_text()
        self.assertEqual(text.count("<OWNER>/<REPO>"), 1)
        self.assertEqual(text.count("<DEFAULT_BRANCH>"), 1)
        self.assertEqual(text.count("<INCLUDE_PRERELEASES>"), 1)
        self.assertEqual(text.count("<MAX_RELEASE_BYTES>"), 1)
        self.assertNotIn("<REPO>", text.replace("<OWNER>/<REPO>", ""))

    def test_reliability_controls_exist(self) -> None:
        text = workflow_text()
        self.assertIn("concurrency:\n", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("timeout-minutes: 120", text)
        self.assertIn("fetch-depth: 1", text)
        self.assertIn("contents: write", text)
        self.assertNotIn("secrets.GITHUB_TOKEN", text)
        self.assertIn("github-fork-autosync-version: __VERSION__", text)
        self.assertIn("MAX_RELEASE_BYTES 的占位符", text)
        self.assertIn("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", text)
        self.assertNotIn("actions/checkout@v7", text)
        self.assertIn('"${UPSTREAM,,}" == "${GITHUB_REPOSITORY,,}"', text)

    def test_release_errors_are_not_swallowed(self) -> None:
        script = embedded_python()
        self.assertNotIn("|| true", script)
        self.assertIn("created draft mirror release", script)
        self.assertIn("上传后校验失败", script)

    def test_ci_runs_actionlint_with_pinned_checkout(self) -> None:
        validate = (ROOT / ".github" / "workflows" / "validate.yml").read_text(encoding="utf-8")
        self.assertIn("actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1", validate)
        self.assertNotIn("actions/checkout@v7", validate)
        self.assertIn("actionlint/cmd/actionlint@v1.7.12", validate)
        self.assertIn("scripts/fork_autosync.py render", validate)


class SnapshotTests(unittest.TestCase):
    def test_snapshot_replaces_only_source_and_second_run_is_a_noop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(repo, *args):
                return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

            upstream, fork = root / "upstream", root / "fork"
            upstream.mkdir()
            git(upstream, "init", "-q", "-b", "main")
            (upstream / "gone").write_text("old")
            git(upstream, "add", ".")
            git(upstream, "-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
            git(root, "clone", "-q", str(upstream), str(fork))
            for repo, name in [(upstream, "vendor.yml"), (fork, "sync-upstream.yml")]:
                folder = repo / ".github/workflows"
                folder.mkdir(parents=True)
                (folder / name).write_text(name)
                if repo == upstream:
                    (repo / "gone").unlink()
                    (repo / "new").write_text("new")
                git(repo, "add", "-A")
                git(repo, "-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", name)
            (fork / "runner.tmp").write_text("not part of upstream")
            git(root, "clone", "-q", "--bare", str(fork), str(root / "target.git"))
            git(fork, "remote", "set-url", "origin", str(root / "target.git"))
            git(fork, "config", f"url.{upstream.as_uri()}.insteadOf", "https://github.com/upstream/demo.git")
            step = workflow_text().split("- name: Align repo with upstream", 1)[1]
            script = textwrap.dedent(step.split("run: |\n", 1)[1].split("\n      #", 1)[0])
            for result in ["synced fork snapshot", "already up to date"]:
                out = subprocess.run(
                    ["bash", "-c", script], cwd=fork, text=True, capture_output=True,
                    env={**os.environ, "DEFAULT_BRANCH": "main", "UPSTREAM": "upstream/demo", "GIT_ALLOW_PROTOCOL": "file"},
                )
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertIn(result, out.stdout)
                self.assertEqual(git(root / "target.git", "ls-tree", "-r", "--name-only", "main").splitlines(),
                                 [".github/workflows/sync-upstream.yml", "new"])
                git(fork, "remote", "remove", "upstream")


class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_mirror_module()
        cls.content = b"hello world"
        cls.digest = "sha256:" + hashlib.sha256(cls.content).hexdigest()
        cls.expected = [{"name": "安装 包.zip", "size": len(cls.content), "sha256": cls.digest}]

    def test_complete_asset_passes(self) -> None:
        release = {
            "assets": [
                {
                    "name": "安装 包.zip",
                    "size": len(self.content),
                    "state": "uploaded",
                    "digest": self.digest.upper(),
                }
            ]
        }
        problems, unknown, _ = self.module.audit_metadata(release, self.expected, False)
        self.assertEqual(problems, [])
        self.assertEqual(unknown, [])

    def test_missing_wrong_size_digest_and_extra_are_reported(self) -> None:
        release = {
            "assets": [
                {"name": "安装 包.zip", "size": 1, "digest": "sha256:00", "state": "uploaded"},
                {"name": "unexpected.txt", "size": 1, "state": "uploaded"},
            ]
        }
        problems, _, extras = self.module.audit_metadata(release, self.expected, False)
        self.assertTrue(any("大小不符" in item for item in problems))
        self.assertEqual(extras, ["unexpected.txt"])

        release["assets"] = [{"name": "安装 包.zip", "size": len(self.content), "digest": "sha256:00", "state": "uploaded"}]
        problems, _, _ = self.module.audit_metadata(release, self.expected, False)
        self.assertTrue(any("SHA-256 不符" in item for item in problems))

    def test_missing_digest_is_failure_when_required(self) -> None:
        release = {"assets": [{"name": "安装 包.zip", "size": len(self.content), "digest": None, "state": "uploaded"}]}
        problems, unknown, _ = self.module.audit_metadata(release, self.expected, True)
        self.assertEqual(unknown, [])
        self.assertTrue(any("未返回 SHA-256" in item for item in problems))


class FakeGitHub:
    """在内存中模拟本工作流使用的 gh 命令，不访问网络。"""

    def __init__(self, fail_upload: bool = False) -> None:
        self.fail_upload = fail_upload
        self.fail_create_after_creating = False
        self.publish_create_before_failing = False
        self.hide_created_release_reads = 0
        self.hidden_release_reads = 0
        self.change_upstream_after_download = False
        self.recent_release_errors = 0
        self.calls: list[tuple[str, ...]] = []
        self.upload_calls = 0
        self.uploads: list[dict[str, object]] = []
        self.files = {"安装 包.zip": b"release bytes", "checksums.txt": b"checksums"}
        self.upstream_release = {
            "id": 101,
            "tag_name": "v1.2.3",
            "name": "Example v1.2.3",
            "body": "上游发布说明",
            "html_url": "https://github.com/upstream/demo/releases/tag/v1.2.3",
            "published_at": "2026-12-20T00:00:00Z",
            "prerelease": False,
            "draft": False,
        }
        self.upstream_releases = [self.upstream_release]
        self.upstream_assets = [
            {
                "name": name,
                "id": 1000 + index,
                "size": len(data),
                "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                "state": "uploaded",
            }
            for index, (name, data) in enumerate(self.files.items())
        ]
        self.releases: list[dict] = []
        self.target_files: dict[tuple[str, str], bytes] = {}

    @staticmethod
    def ok(stdout: str = "") -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")

    @staticmethod
    def fail(message: str) -> subprocess.CompletedProcess:
        return subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr=message)

    def run(self, command, **kwargs):
        args = tuple(command)
        self.calls.append(args)
        assert args[0] == "gh", args
        rest = args[1:]

        if rest[:3] == ("api", "--paginate", "--slurp"):
            endpoint = rest[3]
            if endpoint == "repos/upstream/demo/releases?per_page=100":
                return self.ok(json.dumps([self.upstream_releases]))
            if endpoint == "repos/me/demo/releases?per_page=100":
                if self.hidden_release_reads > 0:
                    self.hidden_release_reads -= 1
                    return self.ok(json.dumps([[]]))
                return self.ok(json.dumps([self.releases]))
            if endpoint == "repos/upstream/demo/releases/101/assets?per_page=100":
                return self.ok(json.dumps([self.upstream_assets]))
        if rest[:2] == ("api", "repos/upstream/demo/releases?per_page=1"):
            return self.ok(json.dumps(self.upstream_releases[:1]))
        if rest[:2] == ("api", "repos/upstream/demo/releases/101"):
            return self.ok(json.dumps(self.upstream_release))
        if rest[:2] == ("api", "repos/me/demo/releases/501"):
            return self.ok(json.dumps(next(rel for rel in self.releases if rel["id"] == 501)))
        if rest[:2] == ("api", "repos/me/demo/releases?per_page=100"):
            if self.recent_release_errors > 0:
                self.recent_release_errors -= 1
                return self.fail("gh: Bad Gateway (HTTP 502)")
            if self.hidden_release_reads > 0:
                self.hidden_release_reads -= 1
                return self.ok("[]")
            return self.ok(json.dumps(self.releases))

        if rest[:2] == ("release", "download"):
            boundary = rest.index("--")
            options, positionals = rest[:boundary], rest[boundary + 1 :]
            assert options[0:2] == ("release", "download")
            tag = positionals[0]
            repo = options[options.index("--repo") + 1]
            directory = Path(options[options.index("--dir") + 1])
            if repo == "upstream/demo":
                files = self.files
            else:
                files = {
                    name: data
                    for (file_tag, name), data in self.target_files.items()
                    if file_tag == tag
                }
            for name, data in files.items():
                (directory / name).write_bytes(data)
            if repo == "upstream/demo" and self.change_upstream_after_download:
                self.change_upstream_after_download = False
                self.upstream_assets[0]["id"] = 9999
            return self.ok()

        if rest[:2] == ("release", "create"):
            boundary = rest.index("--")
            options, positionals = rest[:boundary], rest[boundary + 1 :]
            tag = positionals[0]
            release = {
                "id": 501,
                "tag_name": tag,
                "name": options[options.index("--title") + 1],
                "body": options[options.index("--notes") + 1],
                "draft": True,
                "prerelease": "--prerelease" in options,
                "assets": [],
            }
            self.releases.append(release)
            self.hidden_release_reads = self.hide_created_release_reads
            if self.fail_create_after_creating:
                if self.publish_create_before_failing:
                    release["draft"] = False
                return self.fail("simulated timeout after create")
            return self.ok()

        if rest[:2] == ("release", "upload"):
            self.upload_calls += 1
            if self.fail_upload:
                return self.fail("simulated upload failure")
            boundary = rest.index("--")
            options, positionals = rest[:boundary], rest[boundary + 1 :]
            tag = positionals[0]
            paths = [Path(value) for value in positionals[1:]]
            repo = options[options.index("--repo") + 1]
            clobber = "--clobber" in options
            self.uploads.append(
                {
                    "tag": tag,
                    "repo": repo,
                    "names": [path.name for path in paths],
                    "clobber": clobber,
                }
            )
            release = next(item for item in self.releases if item["tag_name"] == tag)
            assets = {asset["name"]: asset for asset in release["assets"]}
            if clobber:
                for path in paths:
                    assets.pop(path.name, None)
                    self.target_files.pop((tag, path.name), None)
            elif any(path.name in assets for path in paths):
                return self.fail("asset already exists without --clobber")
            for path in paths:
                data = path.read_bytes()
                self.target_files[(tag, path.name)] = data
                assets[path.name] = {
                    "name": path.name,
                    "size": len(data),
                    "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                    "state": "uploaded",
                }
            release["assets"] = list(assets.values())
            return self.ok()

        if rest[:1] == ("api",) and "--method" in rest and rest[rest.index("--method") + 1] == "PATCH":
            release_id = int(rest[rest.index("PATCH") + 1].rsplit("/", 1)[1])
            release = next(item for item in self.releases if item["id"] == release_id)
            for value in rest:
                if value.startswith("draft="):
                    release["draft"] = value.endswith("=true")
                if value.startswith("prerelease="):
                    release["prerelease"] = value.endswith("=true")
            return self.ok(json.dumps(release))

        raise AssertionError(f"未模拟的命令：{rest}")


class ReleaseFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_mirror_module()
        self.environment = {
            "KEEP_DRAFT": "false",
            "UPSTREAM": "upstream/demo",
            "TARGET_REPOSITORY": "me/demo",
            "DEFAULT_BRANCH": "main",
            "AUTOSYNC_VERSION": "2.5.0",
        }

    def invoke(self, fake: FakeGitHub) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        exit_code = 0
        with mock.patch.dict(os.environ, self.environment, clear=False):
            with mock.patch.object(self.module.subprocess, "run", side_effect=fake.run):
                with mock.patch.object(self.module.time, "sleep", return_value=None):
                    try:
                        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                            self.module.main()
                    except SystemExit as error:
                        exit_code = int(error.code)
                    except self.module.CommandError as error:
                        stderr.write(f"::error::{error}")
                        exit_code = 1
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_new_release_is_staged_verified_published_and_idempotent(self) -> None:
        fake = FakeGitHub()
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(fake.releases), 1)
        release = fake.releases[0]
        self.assertFalse(release["draft"])
        names = {asset["name"] for asset in release["assets"]}
        self.assertEqual(names, {"安装 包.zip", "checksums.txt", "fork-autosync-manifest.json"})
        manifest = json.loads(fake.target_files[("v1.2.3", "fork-autosync-manifest.json")])
        self.assertEqual(manifest["source_repository"], "upstream/demo")
        self.assertEqual(manifest["generator"], "github-fork-autosync")
        self.assertEqual(manifest["generator_version"], "2.5.0")
        self.assertEqual(manifest["upstream_release_id"], 101)
        self.assertEqual(len(manifest["assets"]), 2)
        self.assertIn("mirror verified", stdout)
        self.assertTrue(fake.uploads[0]["clobber"])

        before = fake.upload_calls
        fake.calls.clear()
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(fake.upload_calls, before)
        self.assertFalse(any(call[1:3] == ("release", "download") for call in fake.calls))
        self.assertIn("already mirrored and verified", stdout)

    def test_keep_draft_verifies_once_and_cannot_accidentally_publish_on_rerender(self) -> None:
        fake = FakeGitHub()
        self.environment["KEEP_DRAFT"] = "true"
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertIn("draft mirror verified", stdout)
        self.assertTrue(fake.releases[0]["draft"])
        self.assertEqual(len(fake.releases[0]["assets"]), 3)
        fake.calls.clear()
        self.assertEqual(self.invoke(fake)[0], 0)
        self.assertFalse(any(call[1] == "release" or "PATCH" in call for call in fake.calls))
        self.environment["KEEP_DRAFT"] = "false"
        self.assertEqual(self.invoke(fake)[0], 1)
        self.assertTrue(fake.releases[0]["draft"])
        self.assertEqual(fake.upload_calls, 1)

    def test_keep_draft_refuses_already_published_release(self) -> None:
        fake = FakeGitHub()
        self.assertEqual(self.invoke(fake)[0], 0)
        self.environment["KEEP_DRAFT"] = "true"
        fake.calls.clear()
        code, _, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("拒绝接管", stderr)
        self.assertFalse(any(call[1] == "release" or "PATCH" in call for call in fake.calls))

    def test_invalid_keep_draft_never_means_publish(self) -> None:
        fake = FakeGitHub()
        self.environment["KEEP_DRAFT"] = "typo"
        self.assertEqual(self.invoke(fake)[0], 1)
        self.assertEqual(fake.calls, [])

    def test_authenticated_listing_skips_newer_upstream_draft(self) -> None:
        fake = FakeGitHub()
        fake.upstream_releases.insert(0, dict(fake.upstream_release, id=999, draft=True))
        code, _, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertFalse(any("repos/upstream/demo/releases/999" in c for c in fake.calls))
        self.assertEqual(fake.releases[0]["tag_name"], "v1.2.3")

    def test_missing_source_digest_requires_download_even_on_repeat(self) -> None:
        fake = FakeGitHub()
        self.assertEqual(self.invoke(fake)[0], 0)
        fake.calls.clear()
        fake.upstream_assets[0]["digest"] = None
        code, _, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertTrue(any(call[1:3] == ("release", "download") for call in fake.calls))
        self.assertEqual(fake.upload_calls, 1)

    def test_channel_only_drift_is_fixed_with_unchanged_manifest(self) -> None:
        fake = FakeGitHub()
        self.assertEqual(self.invoke(fake)[0], 0)
        fake.releases[0]["prerelease"] = True
        code, _, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertFalse(fake.releases[0]["prerelease"])
        self.assertEqual(fake.upload_calls, 1)

    def test_upload_failure_keeps_release_as_draft(self) -> None:
        fake = FakeGitHub(fail_upload=True)
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertEqual(len(fake.releases), 1)
        self.assertTrue(fake.releases[0]["draft"])
        self.assertNotIn("published verified mirror release", stdout)
        self.assertIn("simulated upload failure", stderr)

    def test_upload_resume_after_interrupted_batch_skips_verified_files(self) -> None:
        class Interrupted(FakeGitHub):
            def run(self, command, **kwargs):
                if command[1:3] == ["release", "upload"] and not self.uploads:
                    # 第一项已被服务端保存，剩余上传在网络中断时失败。
                    super().run(command[:command.index("--") + 3])
                    return self.fail("partial upload failure")
                return super().run(command, **kwargs)

        fake = Interrupted()
        code, _, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(fake.uploads), 2)
        uploaded = [name for batch in fake.uploads for name in batch["names"]]
        self.assertCountEqual(uploaded, [*fake.files, "fork-autosync-manifest.json"])
        self.assertFalse(fake.releases[0]["draft"])

    def test_retry_stops_if_draft_is_published_elsewhere(self) -> None:
        class PublishedDuringUpload(FakeGitHub):
            def run(self, command, **kwargs):
                if command[1:3] == ["release", "upload"] and not self.uploads:
                    super().run(command[:command.index("--") + 3])
                    self.releases[0]["draft"] = False
                    return self.fail("lost connection")
                return super().run(command, **kwargs)

        fake = PublishedDuringUpload()
        code, _, stderr = self.invoke(fake)
        self.assertEqual(code, 1, stderr)
        self.assertEqual(len(fake.uploads), 1)
        self.assertEqual(len(fake.releases[0]["assets"]), 1)

    def test_draft_resumes_after_restart_without_replacing_good_files(self) -> None:
        fake = FakeGitHub()
        self.environment["KEEP_DRAFT"] = "true"
        self.assertEqual(self.invoke(fake)[0], 0)
        release = fake.releases[0]
        removed = release["assets"].pop(0)["name"]
        del fake.target_files[(release["tag_name"], removed)]
        code, _, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(fake.uploads[-1]["names"], [removed])
        self.assertTrue(release["draft"])

    def test_manifest_only_upgrade_does_not_transfer_binaries_in_either_mode(self) -> None:
        for mode in ("true", "false"):
            with self.subTest(keep_draft=mode):
                fake = FakeGitHub()
                self.environment.update(KEEP_DRAFT=mode, AUTOSYNC_VERSION="2.5.0")
                self.assertEqual(self.invoke(fake)[0], 0)
                fake.calls.clear()
                self.environment["AUTOSYNC_VERSION"] = "2.6.0"
                code, _, stderr = self.invoke(fake)
                self.assertEqual(code, 0, stderr)
                self.assertFalse(any(call[1:3] == ("release", "download") for call in fake.calls))
                self.assertEqual(fake.uploads[-1]["names"], ["fork-autosync-manifest.json"])
                manifest = json.loads(fake.target_files[("v1.2.3", "fork-autosync-manifest.json")])
                self.assertEqual(manifest["generator_version"], "2.6.0")
                self.assertEqual(fake.releases[0]["draft"], mode == "true")

    def test_download_errors_do_not_include_signed_urls_in_logs(self) -> None:
        class DownloadError(FakeGitHub):
            def run(self, command, **kwargs):
                if command[1:3] == ["release", "download"]:
                    return self.fail('Get "https://example.org/file?sig=private-link": connection refused')
                return super().run(command, **kwargs)

        code, stdout, stderr = self.invoke(DownloadError())
        self.assertEqual(code, 1)
        self.assertNotIn("private-link", stdout + stderr)
        self.assertIn("connection refused", stderr)

    def test_stable_only_mode_skips_newer_prerelease(self) -> None:
        fake = FakeGitHub()
        prerelease = dict(fake.upstream_release)
        prerelease.update(
            id=102,
            tag_name="v2.0.0-beta.1",
            name="v2.0.0 beta",
            prerelease=True,
        )
        fake.upstream_releases = [prerelease, fake.upstream_release]
        self.environment["INCLUDE_PRERELEASES"] = "false"

        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual([release["tag_name"] for release in fake.releases], ["v1.2.3"])
        self.assertFalse(fake.releases[0]["prerelease"])

    def test_leading_dash_release_tag_is_rejected_before_any_release_call(self) -> None:
        fake = FakeGitHub()
        fake.upstream_release["tag_name"] = "--output=unexpected-file"
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("拒绝不安全的 Release 标签", stderr)
        release_calls = [call for call in fake.calls if call[1:3] in (("release", "download"), ("release", "create"))]
        self.assertEqual(release_calls, [])

    def test_existing_unmarked_release_is_not_taken_over(self) -> None:
        fake = FakeGitHub()
        fake.releases.append(
            {
                "id": 777,
                "tag_name": "v1.2.3",
                "name": "我自己的发布草稿",
                "body": "人工维护",
                "draft": True,
                "prerelease": False,
                "assets": [],
            }
        )
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("拒绝接管", stderr)
        self.assertEqual(fake.upload_calls, 0)
        self.assertTrue(fake.releases[0]["draft"])
        self.assertEqual(fake.releases[0]["name"], "我自己的发布草稿")

    def test_ambiguous_draft_create_recovers_by_tag_lookup(self) -> None:
        fake = FakeGitHub()
        fake.fail_create_after_creating = True
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(fake.releases), 1)
        self.assertFalse(fake.releases[0]["draft"])
        self.assertIn("但目标 Release 已存在", stdout)
        self.assertIn("mirror verified", stdout)

    def test_draft_creation_waits_for_eventual_list_visibility(self) -> None:
        fake = FakeGitHub()
        fake.hide_created_release_reads = 2
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(fake.releases), 1)
        self.assertFalse(fake.releases[0]["draft"])
        self.assertIn("目标 Release 暂未出现在列表中", stdout)
        self.assertIn("mirror verified", stdout)

    def test_draft_creation_tolerates_transient_polling_error(self) -> None:
        fake = FakeGitHub()
        fake.recent_release_errors = 1
        fake.hide_created_release_reads = 1
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertIn("查询目标 Release 暂时失败", stdout)
        self.assertIn("mirror verified", stdout)

    def test_legacy_published_mirror_only_adds_missing_manifest(self) -> None:
        fake = FakeGitHub()
        existing_assets = [
            {
                "name": name,
                "size": len(data),
                "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                "state": "uploaded",
            }
            for name, data in fake.files.items()
        ]
        fake.releases.append(
            {
                "id": 778,
                "tag_name": "v1.2.3",
                "name": "demo v1.2.3（镜像备份）",
                "body": "旧版自动镜像",
                "draft": False,
                "prerelease": False,
                "assets": existing_assets,
            }
        )
        for name, data in fake.files.items():
            fake.target_files[("v1.2.3", name)] = data

        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(fake.uploads), 1)
        self.assertTrue(fake.uploads[0]["clobber"])
        self.assertEqual(fake.uploads[0]["names"], ["fork-autosync-manifest.json"])
        self.assertFalse(fake.releases[0]["draft"])
        for name, data in fake.files.items():
            self.assertEqual(fake.target_files[("v1.2.3", name)], data)
        self.assertIn("mirror verified", stdout)

    def test_published_mirror_with_wrong_digest_is_reported_without_clobber(self) -> None:
        fake = FakeGitHub()
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        release = fake.releases[0]
        damaged = next(asset for asset in release["assets"] if asset["name"] == "checksums.txt")
        damaged["digest"] = "sha256:" + "0" * 64
        before = fake.upload_calls

        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("拒绝自动覆盖", stderr)
        self.assertIn("REPLACE_PUBLISHED_ASSETS", stderr)
        self.assertEqual(fake.upload_calls, before)
        self.assertEqual(fake.target_files[("v1.2.3", "checksums.txt")], b"checksums")

    def test_explicit_confirmation_replaces_only_changed_and_missing_upstream_assets(self) -> None:
        fake = FakeGitHub()
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)

        new_checksums = b"updated checksums"
        new_asset = b"brand new asset"
        fake.files["checksums.txt"] = new_checksums
        fake.files["new.bin"] = new_asset
        checksums = next(asset for asset in fake.upstream_assets if asset["name"] == "checksums.txt")
        checksums["size"] = len(new_checksums)
        checksums["digest"] = "sha256:" + hashlib.sha256(new_checksums).hexdigest()
        fake.upstream_assets.append(
            {
                "name": "new.bin",
                "id": 1002,
                "size": len(new_asset),
                "digest": "sha256:" + hashlib.sha256(new_asset).hexdigest(),
                "state": "uploaded",
            }
        )
        self.environment["REPLACE_PUBLISHED_ASSETS"] = "REPLACE_PUBLISHED_ASSETS"
        before_uploads = len(fake.uploads)

        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertIn("显式确认", stdout)
        self.assertIn("explicitly confirmed upstream files", stdout)
        self.assertEqual(fake.target_files[("v1.2.3", "checksums.txt")], new_checksums)
        self.assertEqual(fake.target_files[("v1.2.3", "new.bin")], new_asset)
        self.assertEqual(fake.target_files[("v1.2.3", "安装 包.zip")], b"release bytes")
        new_uploads = fake.uploads[before_uploads:]
        self.assertTrue(any(upload["clobber"] and "checksums.txt" in upload["names"] for upload in new_uploads))
        self.assertIn("mirror verified", stdout)

    def test_published_manifest_refreshes_when_only_upstream_notes_change(self) -> None:
        fake = FakeGitHub()
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        before_uploads = len(fake.uploads)
        fake.upstream_release["body"] = "维护者只修改了发布说明"

        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(len(fake.uploads), before_uploads + 1)
        self.assertEqual(fake.uploads[-1]["names"], ["fork-autosync-manifest.json"])
        self.assertTrue(fake.uploads[-1]["clobber"])
        self.assertIn("refreshed generated mirror manifest", stdout)

    def test_published_repair_accepts_preserved_assets_without_api_digest(self) -> None:
        fake = FakeGitHub()
        existing_assets = [
            {"name": name, "size": len(data), "state": "uploaded"}
            for name, data in fake.files.items()
        ]
        fake.releases.append(
            {
                "id": 779,
                "tag_name": "v1.2.3",
                "name": "demo v1.2.3（镜像备份）",
                "body": "旧版自动镜像",
                "draft": False,
                "prerelease": False,
                "assets": existing_assets,
            }
        )
        for name, data in fake.files.items():
            fake.target_files[("v1.2.3", name)] = data

        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertIn("mirror verified", stdout)

    def test_additive_upload_retries_only_assets_still_missing_after_partial_success(self) -> None:
        class PartialUploadGitHub(FakeGitHub):
            def __init__(self) -> None:
                super().__init__()
                self.partial_done = False

            def run(self, command, **kwargs):
                rest = tuple(command[1:])
                if rest[:2] == ("release", "upload") and "--clobber" not in rest and not self.partial_done:
                    self.partial_done = True
                    boundary = rest.index("--")
                    options, positionals = rest[:boundary], rest[boundary + 1 :]
                    first_only = ("gh", *options, "--", positionals[0], positionals[1])
                    super().run(first_only)
                    return self.fail("simulated partial batch failure")
                return super().run(command, **kwargs)

        fake = PartialUploadGitHub()
        fake.files = {"a.bin": b"A", "b.bin": b"B"}
        fake.upstream_assets = [
            {
                "name": name,
                "size": len(data),
                "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                "state": "uploaded",
            }
            for name, data in fake.files.items()
        ]
        fake.releases.append(
            {
                "id": 780,
                "tag_name": "v1.2.3",
                "name": "demo v1.2.3（镜像备份）",
                "body": "旧版空镜像",
                "draft": False,
                "prerelease": False,
                "assets": [],
            }
        )

        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(fake.uploads[0]["names"], ["a.bin"])
        self.assertEqual(fake.uploads[1]["names"], ["b.bin"])
        self.assertEqual(fake.uploads[2]["names"], ["fork-autosync-manifest.json"])
        self.assertEqual({asset["name"] for asset in fake.releases[0]["assets"]}, {"a.bin", "b.bin", "fork-autosync-manifest.json"})
        self.assertIn("只重试仍缺失的 1 个附件", stdout)

    def test_recovered_release_published_before_lookup_is_not_clobbered(self) -> None:
        fake = FakeGitHub()
        fake.fail_create_after_creating = True
        fake.publish_create_before_failing = True
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("已被发布或状态发生变化", stderr)
        self.assertEqual(fake.upload_calls, 0)
        self.assertFalse(fake.releases[0]["draft"])

    def test_unsafe_asset_name_is_rejected_before_download(self) -> None:
        fake = FakeGitHub()
        fake.upstream_assets.append(
            {"name": "../escape.bin", "size": 1, "digest": "sha256:" + "0" * 64, "state": "uploaded"}
        )
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("上游附件名不安全", stderr)
        self.assertFalse(any(call[1:3] == ("release", "download") for call in fake.calls))

    def test_incomplete_upstream_upload_waits_without_creating_a_release(self) -> None:
        fake = FakeGitHub()
        fake.upstream_assets[0]["state"] = "starter"
        code, _, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("上游附件尚未上传完成", stderr)
        self.assertFalse(any(call[1] == "release" for call in fake.calls))

    def test_upstream_release_change_during_download_is_rejected(self) -> None:
        fake = FakeGitHub()
        fake.change_upstream_after_download = True
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("上游 Release 在下载期间发生变化", stderr)
        self.assertEqual(fake.releases, [])
        self.assertEqual(fake.upload_calls, 0)

    def test_published_mirror_syncs_prerelease_channel_metadata(self) -> None:
        fake = FakeGitHub()
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertFalse(fake.releases[0]["prerelease"])

        fake.upstream_release["prerelease"] = True
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertTrue(fake.releases[0]["prerelease"])
        self.assertIn("updated published mirror release metadata", stdout)

    def test_disk_capacity_preflight_stops_before_download(self) -> None:
        fake = FakeGitHub()
        with mock.patch.object(self.module.shutil, "disk_usage", return_value=types.SimpleNamespace(free=0)):
            code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("runner 可用磁盘不足", stderr)
        self.assertFalse(any(call[1:3] == ("release", "download") for call in fake.calls))

    def test_configured_release_size_limit_stops_before_download(self) -> None:
        fake = FakeGitHub()
        self.environment["MAX_RELEASE_BYTES"] = "1"
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertIn("超过 MAX_RELEASE_BYTES=1 上限", stderr)
        self.assertFalse(any(call[1:3] == ("release", "download") for call in fake.calls))


if __name__ == "__main__":
    unittest.main()

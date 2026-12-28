from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import tempfile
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
        },
        clear=False,
    ):
        exec(compile(embedded_python(), module.__file__, "exec"), module.__dict__)
    return module


class WorkflowStructureTests(unittest.TestCase):
    def test_embedded_python_compiles(self) -> None:
        compile(embedded_python(), "embedded-mirror.py", "exec")

    def test_only_two_configuration_placeholders_are_used(self) -> None:
        text = workflow_text()
        self.assertEqual(text.count("<OWNER>/<REPO>"), 2)  # 一行说明 + 一个真实配置
        self.assertEqual(text.count("<DEFAULT_BRANCH>"), 2)
        self.assertNotIn("<REPO>", text.replace("<OWNER>/<REPO>", ""))

    def test_reliability_controls_exist(self) -> None:
        text = workflow_text()
        self.assertIn("concurrency:\n", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("timeout-minutes: 120", text)
        self.assertIn("fetch-depth: 1", text)
        self.assertIn("contents: write", text)
        self.assertNotIn("secrets.GITHUB_TOKEN", text)

    def test_release_errors_are_not_swallowed(self) -> None:
        script = embedded_python()
        self.assertNotIn("|| true", script)
        self.assertIn("created draft mirror release", script)
        self.assertIn("上传后校验失败", script)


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

        release["assets"] = [{"name": "安装 包.zip", "size": len(self.content), "digest": "sha256:00"}]
        problems, _, _ = self.module.audit_metadata(release, self.expected, False)
        self.assertTrue(any("SHA-256 不符" in item for item in problems))

    def test_missing_digest_is_failure_when_required(self) -> None:
        release = {"assets": [{"name": "安装 包.zip", "size": len(self.content), "digest": None}]}
        problems, unknown, _ = self.module.audit_metadata(release, self.expected, True)
        self.assertEqual(unknown, [])
        self.assertTrue(any("未返回 SHA-256" in item for item in problems))


class FakeGitHub:
    """在内存中模拟本工作流使用的 gh 命令，不访问网络。"""

    def __init__(self, fail_upload: bool = False) -> None:
        self.fail_upload = fail_upload
        self.calls: list[tuple[str, ...]] = []
        self.upload_calls = 0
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
        self.upstream_assets = [
            {
                "name": name,
                "size": len(data),
                "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                "state": "uploaded",
            }
            for name, data in self.files.items()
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
                return self.ok(json.dumps([self.releases]))
            if endpoint == "repos/me/demo/releases?per_page=100":
                return self.ok(json.dumps([self.releases]))
            if endpoint == "repos/upstream/demo/releases/101/assets?per_page=100":
                return self.ok(json.dumps([self.upstream_assets]))
        if rest[:2] == ("api", "repos/upstream/demo/releases?per_page=1"):
            return self.ok(json.dumps([self.upstream_release]))
        if rest[:2] == ("api", "repos/upstream/demo/releases/101"):
            return self.ok(json.dumps(self.upstream_release))

        if rest[:2] == ("release", "download"):
            tag, repo, directory = rest[2], rest[rest.index("--repo") + 1], Path(rest[rest.index("--dir") + 1])
            files = self.files if repo == "upstream/demo" else {
                name: self.target_files[(tag, name)]
                for (_, name) in self.target_files.keys()
                if _ == tag
            }
            for name, data in files.items():
                (directory / name).write_bytes(data)
            return self.ok()

        if rest[:2] == ("release", "create"):
            tag = rest[2]
            release = {
                "id": 501,
                "tag_name": tag,
                "name": "mirror",
                "body": "",
                "draft": True,
                "prerelease": "--prerelease" in rest,
                "assets": [],
            }
            self.releases.append(release)
            return self.ok()

        if rest[:2] == ("release", "upload"):
            self.upload_calls += 1
            if self.fail_upload:
                return self.fail("simulated upload failure")
            tag = rest[2]
            begin = 3
            end = rest.index("--repo")
            release = next(item for item in self.releases if item["tag_name"] == tag)
            assets = {asset["name"]: asset for asset in release["assets"]}
            for raw_path in rest[begin:end]:
                path = Path(raw_path)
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
            release["draft"] = not any(value == "draft=false" for value in rest)
            return self.ok(json.dumps(release))

        raise AssertionError(f"未模拟的命令：{rest}")


class ReleaseFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = load_mirror_module()
        self.environment = {
            "UPSTREAM": "upstream/demo",
            "TARGET_REPOSITORY": "me/demo",
            "DEFAULT_BRANCH": "main",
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
        self.assertEqual(manifest["upstream_release_id"], 101)
        self.assertEqual(len(manifest["assets"]), 2)
        self.assertIn("mirror verified", stdout)

        before = fake.upload_calls
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 0, stderr)
        self.assertEqual(fake.upload_calls, before)
        self.assertIn("already mirrored and verified", stdout)

    def test_upload_failure_keeps_release_as_draft(self) -> None:
        fake = FakeGitHub(fail_upload=True)
        code, stdout, stderr = self.invoke(fake)
        self.assertEqual(code, 1)
        self.assertEqual(len(fake.releases), 1)
        self.assertTrue(fake.releases[0]["draft"])
        self.assertNotIn("published verified mirror release", stdout)
        self.assertIn("simulated upload failure", stderr)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""生成或安装 github-fork-autosync 的同步工作流。"""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]
SKILL_VERSION = "2.6.0"
TEMPLATE = ROOT / "references" / "sync-upstream.yml"
UPSTREAM_VALUE = "<OWNER>/<REPO>"
BRANCH_VALUE = "<DEFAULT_BRANCH>"
PRERELEASE_VALUE = "<INCLUDE_PRERELEASES>"
MAX_RELEASE_VALUE = "<MAX_RELEASE_BYTES>"
WORKFLOW_RELATIVE_PATH = Path(".github") / "workflows" / "sync-upstream.yml"
UPSTREAM_LINE = "      UPSTREAM: <OWNER>/<REPO>"
BRANCH_LINE = "      DEFAULT_BRANCH: <DEFAULT_BRANCH>"
PRERELEASE_LINE = "      INCLUDE_PRERELEASES: <INCLUDE_PRERELEASES>"
MAX_RELEASE_LINE = "      MAX_RELEASE_BYTES: <MAX_RELEASE_BYTES>"
KEEP_DRAFT_LINE = '      KEEP_DRAFT: "false"'
VERSION_ENV_LINE = '      AUTOSYNC_VERSION: "__VERSION__"'
UPSTREAM_URL_LINE = "# Upstream-URL: __UPSTREAM_URL__"
VERSION_LINE = "# github-fork-autosync-version: __VERSION__"
MANIFEST_NAME = "fork-autosync-manifest.json"
CANONICAL_TITLE_SUFFIX = "（自动镜像备份）"
DRAFT_TITLE_SUFFIX = "（仅草稿备份）"
LEGACY_TITLE_SUFFIXES = ("（镜像备份）", "(mirror)")


def validate_repo_slug(value: str, label: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value):
        raise ValueError(f"{label}必须为 owner/repo 格式，例如 torvalds/linux")


def validate_inputs(upstream: str, branch: str) -> None:
    validate_repo_slug(upstream, "上游仓库")
    if not branch:
        raise ValueError("分支名不能为空")
    if branch.startswith("-"):
        raise ValueError("分支名不能以 - 开头")
    if "${{" in branch or "}}" in branch:
        raise ValueError("分支名不能包含 GitHub Actions 表达式标记")
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in branch):
        raise ValueError("分支名不能包含空白或控制字符")
    if any(char in branch for char in "~^:?*[\\"):
        raise ValueError("分支名包含 Git 不允许的字符")
    if branch == "@" or ".." in branch or "@{" in branch or "//" in branch:
        raise ValueError("分支名不是合法的 Git 引用")
    if branch.startswith(("/", ".")) or branch.endswith(("/", ".", ".lock")):
        raise ValueError("分支名不是合法的 Git 引用")
    for component in branch.split("/"):
        if not component or component.startswith(".") or component.endswith(".lock"):
            raise ValueError("分支名不是合法的 Git 引用")


def render_workflow(
    upstream: str,
    branch: str,
    include_prereleases: bool = True,
    max_release_bytes: int = 0,
    keep_draft: bool = False,
) -> str:
    validate_inputs(upstream, branch)
    if not isinstance(max_release_bytes, int) or max_release_bytes < 0:
        raise ValueError("MAX_RELEASE_BYTES 必须是非负整数")
    template = TEMPLATE.read_text(encoding="utf-8")
    if (
        template.count(UPSTREAM_LINE) != 1
        or template.count(BRANCH_LINE) != 1
        or template.count(PRERELEASE_LINE) != 1
        or template.count(MAX_RELEASE_LINE) != 1
        or template.count(KEEP_DRAFT_LINE) != 1
        or template.count(VERSION_ENV_LINE) != 1
        or template.count(UPSTREAM_URL_LINE) != 1
        or template.count(VERSION_LINE) != 1
    ):
        raise RuntimeError("模板中的配置占位符数量异常")
    rendered = template.replace(
        UPSTREAM_LINE, f"      UPSTREAM: {json.dumps(upstream, ensure_ascii=False)}"
    ).replace(
        BRANCH_LINE, f"      DEFAULT_BRANCH: {json.dumps(branch, ensure_ascii=False)}"
    ).replace(
        PRERELEASE_LINE,
        f"      INCLUDE_PRERELEASES: {json.dumps('true' if include_prereleases else 'false')}",
    ).replace(
        MAX_RELEASE_LINE,
        f"      MAX_RELEASE_BYTES: {max_release_bytes}",
    ).replace(
        KEEP_DRAFT_LINE,
        '      KEEP_DRAFT: "true"' if keep_draft else KEEP_DRAFT_LINE,
    ).replace(
        VERSION_ENV_LINE,
        f"      AUTOSYNC_VERSION: {json.dumps(SKILL_VERSION)}",
    ).replace(
        UPSTREAM_URL_LINE,
        f"# Upstream-URL: https://github.com/{upstream}",
    ).replace(
        VERSION_LINE,
        f"# github-fork-autosync-version: {SKILL_VERSION}",
    )
    if any(
        value in rendered
        for value in (
            UPSTREAM_VALUE,
            BRANCH_VALUE,
            PRERELEASE_VALUE,
            MAX_RELEASE_VALUE,
            "__VERSION__",
        )
    ):
        raise RuntimeError("模板仍包含未替换的占位符")
    return rendered.replace("\r\n", "\n")


def write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def render_for_destination(args: argparse.Namespace, existing: str) -> str:
    """省略参数时保留旧模板的设置；无法确认的发布策略不可静默重置。"""
    settings = parse_workflow_settings(existing)
    versions = [v for v in (settings["version"], settings["runtime_version"])
                if v and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v)]
    version = max(map(version_tuple, versions), default=())
    managed = bool(version) or any(marker in existing for marker in (
        "# Upstream-URL:", "# github-fork-autosync-version:", "KEEP_DRAFT:", "AUTOSYNC_VERSION:",
    ))

    def resolve(option, name, default, since=()):
        if option is not None:
            return option
        if not managed:
            return default
        value = settings[name]
        key = "DEFAULT_BRANCH" if name == "branch" else name.upper()
        if value is None and version < since and not re.search(rf"(?m)^\s+{key}:", existing):
            if not version and ("AUTOSYNC_VERSION:" in existing or "# github-fork-autosync-version:" in existing):
                raise ValueError(f"旧工作流版本无效，无法确认 {key} 的默认值")
            return default  # 旧版本尚不支持这个选项
        if isinstance(default, bool):
            if value in ("true", "false"):
                return value == "true"
        elif isinstance(default, int):
            if value and re.fullmatch(r"[0-9]+", value):
                return int(value)
        elif value:
            return value
        raise ValueError(f"不能可靠读取旧工作流的 {key}，请修正配置或显式指定该参数")

    branch = resolve(args.branch, "branch", "main")
    include = resolve(args.include_prereleases, "include_prereleases", True, (2, 1, 3))
    limit = resolve(args.max_release_bytes, "max_release_bytes", 0, (2, 3, 0))
    draft = resolve(args.keep_draft, "keep_draft", False, (2, 5, 0))
    return render_workflow(args.upstream, branch, include, limit, draft)


def command_render(args: argparse.Namespace) -> int:
    path = Path(args.output) if args.output else None
    existing = path.read_text(encoding="utf-8-sig") if path and path.is_file() else ""
    rendered = render_for_destination(args, existing)
    if path:
        write_text_lf(path, rendered)
        print(f"已生成 {path}")
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(rendered)
    return 0


def command_install(args: argparse.Namespace) -> int:
    repository = Path(args.repo).resolve()
    if not repository.is_dir():
        raise ValueError(f"目标目录不存在：{repository}")
    current_branch = None
    if not args.skip_git_check:
        if not (repository / ".git").exists():
            raise ValueError("目标目录不是 Git 仓库；确认只写文件时可加 --skip-git-check")
        process = subprocess.run(
            ["git", "-C", str(repository), "symbolic-ref", "--short", "HEAD"],
            text=True,
            capture_output=True,
            check=False,
        )
        if process.returncode:
            raise ValueError((process.stderr or process.stdout).strip() or "无法读取当前 Git 分支")
        current_branch = process.stdout.strip()
    destination = repository / WORKFLOW_RELATIVE_PATH
    existing = destination.read_text(encoding="utf-8-sig") if destination.is_file() else ""
    rendered = render_for_destination(args, existing)

    if destination.exists():
        if existing == rendered:
            print(f"工作流已是最新版本：{destination}")
            return 0
        if not args.force:
            raise ValueError(f"{destination} 已存在且内容不同；确认要覆盖时请加 --force")

    write_text_lf(destination, rendered)
    print(f"已安装工作流：{destination}")
    settings = parse_workflow_settings(rendered)
    mode = "仅保留草稿" if settings["keep_draft"] == "true" else "校验后发布"
    print(f"上游：{args.upstream}；分支：{settings['branch']}；发布策略：{mode}")
    print(f"当前 Git 分支：{current_branch if current_branch is not None else '已跳过检查'}")
    print("下一步：检查差异、提交并运行一次 Actions，然后查看日志与镜像清单。")
    return 0


def normalized_digest(value: object) -> str:
    return str(value or "").strip().lower()


def validate_legacy_release_migration(
    target_release: dict,
    upstream_release: dict,
    target_assets: list[dict],
    upstream_assets: list[dict],
    target_repo: str,
    upstream_repo: str,
    tag: str,
) -> str:
    """验证旧自动镜像 Release 只改标题不会掩盖附件或来源问题。"""
    if target_release.get("tag_name") != tag or upstream_release.get("tag_name") != tag:
        raise ValueError("目标或上游 Release 的 tag 不一致")
    if target_release.get("draft"):
        raise ValueError("只迁移已经发布的旧镜像，草稿请先人工确认")

    upstream_repo_name = upstream_repo.rsplit("/", 1)[1]
    target_repo_name = target_repo.rsplit("/", 1)[1]
    canonical = f"{upstream_repo_name} {tag}{CANONICAL_TITLE_SUFFIX}"
    old_title = str(target_release.get("name") or "").strip()
    if old_title == canonical:
        raise ValueError("Release 标题已经是当前标准格式")

    matched_suffix = next(
        (suffix for suffix in LEGACY_TITLE_SUFFIXES if old_title.casefold().endswith(suffix.casefold())),
        None,
    )
    if matched_suffix is None:
        raise ValueError("旧标题不带已知镜像后缀，拒绝迁移")

    upstream_title = str(upstream_release.get("name") or "").strip()
    title_separator = " " if matched_suffix == "(mirror)" else ""
    allowed_titles = {
        f"{upstream_repo_name} {tag}{title_separator}{matched_suffix}".casefold(),
        f"{target_repo_name} {tag}{title_separator}{matched_suffix}".casefold(),
    }
    if upstream_title:
        allowed_titles.add(f"{upstream_title}{title_separator}{matched_suffix}".casefold())
    if old_title.casefold() not in allowed_titles:
        raise ValueError("旧标题与上游标题、上游仓库名或目标仓库名都不匹配")

    body = str(target_release.get("body") or "").casefold()
    if upstream_repo.casefold() not in body or not any(marker in body for marker in ("镜像", "mirror")):
        raise ValueError("Release 说明缺少原库地址或镜像来源标记")

    upstream_by_name: dict[str, dict] = {}
    for asset in upstream_assets:
        name = str(asset.get("name") or "")
        if not name or name in upstream_by_name:
            raise ValueError(f"上游附件名为空或重复：{name!r}")
        upstream_by_name[name] = asset

    target_by_name: dict[str, dict] = {}
    for asset in target_assets:
        name = str(asset.get("name") or "")
        if not name or name in target_by_name:
            raise ValueError(f"目标附件名为空或重复：{name!r}")
        target_by_name[name] = asset

    extras = sorted(set(target_by_name) - set(upstream_by_name) - {MANIFEST_NAME})
    if extras:
        raise ValueError("目标 Release 存在上游没有的额外附件：" + ", ".join(extras))

    for name, upstream_asset in upstream_by_name.items():
        target_asset = target_by_name.get(name)
        if target_asset is None:
            raise ValueError(f"目标 Release 缺少上游附件：{name}")
        if int(target_asset.get("size", -1)) != int(upstream_asset.get("size", -2)):
            raise ValueError(f"目标附件大小与上游不符：{name}")
        state = target_asset.get("state")
        if state is not None and state != "uploaded":
            raise ValueError(f"目标附件尚未上传完成：{name}")
        upstream_digest = normalized_digest(upstream_asset.get("digest"))
        if upstream_digest and normalized_digest(target_asset.get("digest")) != upstream_digest:
            raise ValueError(f"目标附件 SHA-256 与上游不符：{name}")
    return canonical


def gh_api_json(endpoint: str, method: str = "GET", payload: dict | None = None) -> dict:
    command = [
        "gh",
        "api",
        "--method",
        method,
        "-H",
        "Accept: application/vnd.github+json",
        "-H",
        "X-GitHub-Api-Version: 2022-11-28",
        endpoint,
    ]
    input_text = None
    if method != "GET" or payload is not None:
        command.extend(["--input", "-"])
        input_text = json.dumps(payload or {}, ensure_ascii=False)
    process = subprocess.run(command, input=input_text, text=True, capture_output=True, check=False)
    if process.returncode:
        raise RuntimeError((process.stderr or process.stdout).strip())
    return json.loads(process.stdout)


def gh_api_paginated(endpoint: str) -> list[dict]:
    process = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", endpoint],
        text=True,
        capture_output=True,
        check=False,
    )
    if process.returncode:
        raise RuntimeError((process.stderr or process.stdout).strip())
    pages = json.loads(process.stdout)
    if not isinstance(pages, list):
        raise RuntimeError(f"分页 API 返回格式异常：{endpoint}")
    return [item for page in pages for item in page]


def resolve_upstream_repo(target_repo: str, explicit_upstream: str | None) -> str:
    target_details = gh_api_json(f"repos/{target_repo}")
    if explicit_upstream:
        upstream_repo = explicit_upstream
        validate_repo_slug(upstream_repo, "上游仓库")
    else:
        upstream_repo = (target_details.get("parent") or {}).get("full_name")
        if not upstream_repo:
            raise ValueError("目标仓库不是带 parent 的 Fork；请显式传入 --upstream owner/repo")
    if upstream_repo.casefold() == target_repo.casefold():
        raise ValueError("上游仓库不能指向目标仓库自身")
    return upstream_repo


def fetch_release_bundle(target_repo: str, upstream_repo: str, tag: str):
    encoded_tag = quote(tag, safe="")
    target_release = gh_api_json(f"repos/{target_repo}/releases/tags/{encoded_tag}")
    upstream_release = gh_api_json(f"repos/{upstream_repo}/releases/tags/{encoded_tag}")
    target_assets = gh_api_paginated(f"repos/{target_repo}/releases/{target_release['id']}/assets?per_page=100")
    upstream_assets = gh_api_paginated(
        f"repos/{upstream_repo}/releases/{upstream_release['id']}/assets?per_page=100"
    )
    return target_release, upstream_release, target_assets, upstream_assets


def command_migrate_release_title(args: argparse.Namespace) -> int:
    validate_repo_slug(args.repo, "目标仓库")
    if not args.tag or args.tag.startswith("-") or any(char.isspace() for char in args.tag):
        raise ValueError("Release tag 不能为空、不能以 - 开头或包含空白")

    upstream_repo = resolve_upstream_repo(args.repo, args.upstream)
    target_release, upstream_release, target_assets, upstream_assets = fetch_release_bundle(
        args.repo, upstream_repo, args.tag
    )
    canonical = validate_legacy_release_migration(
        target_release,
        upstream_release,
        target_assets,
        upstream_assets,
        args.repo,
        upstream_repo,
        args.tag,
    )

    print(f"目标：{args.repo} tag={args.tag}")
    print(f"旧标题：{target_release.get('name')}")
    print(f"新标题：{canonical}")
    if not args.apply:
        print("校验通过；当前为 dry-run，确认后加 --apply 才会修改 Release 标题。")
        return 0

    updated = gh_api_json(
        f"repos/{args.repo}/releases/{target_release['id']}",
        method="PATCH",
        payload={"name": canonical},
    )
    if updated.get("name") != canonical:
        raise RuntimeError("GitHub 未返回预期的更新后标题")
    print("已迁移 Release 标题；附件、说明和发布状态均未修改。")
    return 0


def canonical_release_title(upstream_repo: str, tag: str) -> str:
    return f"{upstream_repo.rsplit('/', 1)[1]} {tag}{CANONICAL_TITLE_SUFFIX}"


def command_scan_legacy_titles(args: argparse.Namespace) -> int:
    validate_repo_slug(args.repo, "目标仓库")
    upstream_repo = resolve_upstream_repo(args.repo, args.upstream)
    releases = gh_api_paginated(f"repos/{args.repo}/releases?per_page=100")
    results = []
    for release in releases:
        tag = str(release.get("tag_name") or "")
        title = str(release.get("name") or "")
        canonical = canonical_release_title(upstream_repo, tag)
        result = {
            "tag": tag,
            "title": title,
            "canonical": canonical,
            "status": "blocked",
            "reason": "",
        }
        if title == canonical:
            result["status"] = "current"
        elif release.get("draft"):
            result["reason"] = "草稿需要人工确认"
        elif not tag:
            result["reason"] = "Release 缺少 tag"
        else:
            try:
                target_release, upstream_release, target_assets, upstream_assets = fetch_release_bundle(
                    args.repo, upstream_repo, tag
                )
                validate_legacy_release_migration(
                    target_release,
                    upstream_release,
                    target_assets,
                    upstream_assets,
                    args.repo,
                    upstream_repo,
                    tag,
                )
                result["status"] = "migratable"
            except (RuntimeError, ValueError) as error:
                result["reason"] = str(error)
        results.append(result)

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(f"目标：{args.repo}；上游：{upstream_repo}")
        for item in results:
            line = f"[{item['status']}] {item['tag'] or '(no tag)'} · {item['title']}"
            if item["status"] == "migratable":
                line += f" -> {item['canonical']}"
            elif item["reason"]:
                line += f" · {item['reason']}"
            print(line)
        counts = {}
        for item in results:
            counts[item["status"]] = counts.get(item["status"], 0) + 1
        print("汇总：" + "，".join(f"{key}={value}" for key, value in sorted(counts.items())))
    return 0


def parse_workflow_version(workflow_text: str) -> str | None:
    match = re.search(r"^# github-fork-autosync-version: ([0-9]+\.[0-9]+\.[0-9]+)\s*$", workflow_text, re.MULTILINE)
    return match.group(1) if match else None


def version_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def parse_workflow_settings(workflow_text: str) -> dict[str, str | None]:
    def setting(name: str) -> str | None:
        values = re.findall(rf"^[ \t]+{name}:[ \t]*(.*)$", workflow_text, re.MULTILINE)
        if len(values) != 1:
            return None
        # 生成器使用 JSON 双引号；分支名中的 #、引号不是注释或分隔符。
        value = values[0].strip()
        if value.startswith('"'):
            try:
                decoded, end = json.JSONDecoder().raw_decode(value)
                return decoded if re.fullmatch(r"(?:[ \t]+#.*)?", value[end:]) else None
            except ValueError:
                return None
        if value.startswith("'"):
            quoted = re.fullmatch(r"'((?:[^']|'')*)'(?:[ \t]+#.*)?", value)
            return quoted.group(1).replace("''", "'") if quoted else None
        value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        return value if value and not value.startswith("#") else None

    url_match = re.search(r"^# Upstream-URL: (\S+)\s*$", workflow_text, re.MULTILINE)
    return {
        "version": parse_workflow_version(workflow_text),
        "runtime_version": setting("AUTOSYNC_VERSION"),
        "upstream": setting("UPSTREAM"),
        "branch": setting("DEFAULT_BRANCH"),
        "include_prereleases": setting("INCLUDE_PRERELEASES"),
        "keep_draft": setting("KEEP_DRAFT"),
        "max_release_bytes": setting("MAX_RELEASE_BYTES"),
        "upstream_url": url_match.group(1) if url_match else None,
    }


def command_check_updates(args: argparse.Namespace) -> int:
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", args.owner):
        raise ValueError("owner 必须是合法的 GitHub 用户名或组织名")
    ignored = {
        value.strip().casefold()
        for value in (args.ignore or "").split(",")
        if value.strip()
    }
    current_user = gh_api_json("user").get("login")
    if current_user and str(current_user).casefold() == args.owner.casefold():
        repos = gh_api_paginated("user/repos?affiliation=owner&visibility=all&per_page=100")
    else:
        repos = gh_api_paginated(f"users/{args.owner}/repos?type=owner&per_page=100")
    forks = [
        repo
        for repo in repos
        if repo.get("fork")
        and repo["full_name"].casefold() not in ignored
        and repo["name"].casefold() not in ignored
    ]

    def inspect(repo: dict) -> dict:
        full_name = repo["full_name"]
        branch = repo["default_branch"]
        try:
            content_response = gh_api_json(
                f"repos/{full_name}/contents/.github/workflows/sync-upstream.yml?ref={quote(branch, safe='')}"
            )
            if not content_response.get("content"):
                raise RuntimeError("API 未返回工作流内容")
            encoded = "".join(content_response["content"].split())
            text = base64.b64decode(encoded, validate=True).decode("utf-8-sig")
            installed = parse_workflow_version(text)
        except (RuntimeError, ValueError) as error:
            if "HTTP 404" in str(error):
                if args.only_with_workflow:
                    return {"_skip": True}
                return {"repo": full_name, "installed": None, "latest": SKILL_VERSION, "status": "missing", "error": ""}
            return {
                "repo": full_name,
                "installed": None,
                "latest": SKILL_VERSION,
                "status": "query_error",
                "error": str(error),
            }
        config_issues: list[str] = []
        if args.verify_config:
            settings = parse_workflow_settings(text)
            try:
                details = gh_api_json(f"repos/{full_name}")
                parent = details.get("parent") or {}
                expected_upstream = parent.get("full_name")
                expected_branch = parent.get("default_branch")
                if not expected_upstream or not expected_branch:
                    raise RuntimeError("未返回完整的上游仓库和默认分支")
                if settings["upstream"] != expected_upstream:
                    config_issues.append(f"UPSTREAM={settings['upstream']} != {expected_upstream}")
                expected_url = f"https://github.com/{expected_upstream}"
                if settings["upstream_url"] != expected_url:
                    config_issues.append(f"Upstream-URL={settings['upstream_url']} != {expected_url}")
                if settings["branch"] != expected_branch:
                    config_issues.append(f"DEFAULT_BRANCH={settings['branch']} != {expected_branch}")
            except (RuntimeError, ValueError) as error:
                return {"repo": full_name, "installed": installed, "latest": SKILL_VERSION,
                        "status": "query_error", "error": f"无法读取 parent 做配置校验：{error}"}
            if installed and version_tuple(installed) >= (2, 4, 0) and settings["runtime_version"] != installed:
                config_issues.append(f"AUTOSYNC_VERSION={settings['runtime_version']} != {installed}")
            if settings["include_prereleases"] not in ("true", "false"):
                config_issues.append("INCLUDE_PRERELEASES 不是 true/false")
            if installed and version_tuple(installed) >= (2, 5, 0) and settings["keep_draft"] not in ("true", "false"):
                config_issues.append("KEEP_DRAFT 不是 true/false")
            if settings["max_release_bytes"] is None or not str(settings["max_release_bytes"]).isdigit():
                config_issues.append("MAX_RELEASE_BYTES 不是非负整数")
        if installed is None:
            state = "legacy"
        elif version_tuple(installed) < version_tuple(SKILL_VERSION):
            state = "outdated"
        elif version_tuple(installed) > version_tuple(SKILL_VERSION):
            state = "newer_than_cli"
        else:
            state = "current"
        if state in ("current", "newer_than_cli") and config_issues:
            state = "config_drift"
        return {
            "repo": full_name,
            "installed": installed,
            "latest": SKILL_VERSION,
            "status": state,
            "config_issues": config_issues,
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
        results = [
            item
            for item in executor.map(inspect, sorted(forks, key=lambda item: item["full_name"].casefold()))
            if not item.get("_skip")
        ]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for item in results:
            line = f"{item['status']:16} {item['repo']} installed={item['installed'] or '-'} latest={item['latest']}"
            if item.get("config_issues"):
                line += " · " + "；".join(item["config_issues"])
            if item.get("error"):
                line += " · " + item["error"]
            print(line)
        counts = {}
        for item in results:
            counts[item["status"]] = counts.get(item["status"], 0) + 1
        print("汇总：" + "，".join(f"{key}={value}" for key, value in sorted(counts.items())))
    return 1 if any(item["status"] not in ("current", "newer_than_cli") for item in results) else 0


def command_inventory(args: argparse.Namespace) -> int:
    validate_repo_slug(args.repo, "目标仓库")
    details = gh_api_json(f"repos/{args.repo}")
    parent = details.get("parent") or {}
    releases = gh_api_paginated(f"repos/{args.repo}/releases?per_page=100")
    markers = (CANONICAL_TITLE_SUFFIX, DRAFT_TITLE_SUFFIX, *LEGACY_TITLE_SUFFIXES)
    rows = []
    for release in releases:
        title = str(release.get("name") or "")
        if not any(title.casefold().endswith(marker.casefold()) for marker in markers):
            continue
        assets = release.get("assets") or []
        manifest_present = any(asset.get("name") == MANIFEST_NAME for asset in assets)
        upstream_assets = [asset for asset in assets if asset.get("name") != MANIFEST_NAME]
        rows.append(
            {
                "tag": release.get("tag_name"),
                "title": title,
                "draft": bool(release.get("draft")),
                "prerelease": bool(release.get("prerelease")),
                "published_at": release.get("published_at"),
                "asset_count": len(upstream_assets),
                "total_bytes": sum(int(asset.get("size") or 0) for asset in assets),
                "manifest_present": manifest_present,
            }
        )
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        upstream = parent.get("full_name") or "(未读取到 parent)"
        print(f"目标：{args.repo}；上游：{upstream}；自动镜像 Release：{len(rows)}")
        for row in rows:
            print(
                f"{row['tag']} · {row['title']} · 上游附件={row['asset_count']} · "
                f"总大小={row['total_bytes']} bytes · manifest={row['manifest_present']}"
            )
        print(f"累计：{len(rows)} 个镜像，{sum(row['total_bytes'] for row in rows)} bytes")
    return 0


def add_render_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--upstream", required=True, help="上游仓库 owner/repo")
    parser.add_argument("--branch", help="同步分支，首次默认 main，升级时沿用原值")
    channel = parser.add_mutually_exclusive_group()
    channel.add_argument("--stable-only", dest="include_prereleases", action="store_false", help="只选稳定版")
    channel.add_argument("--include-prereleases", action="store_true", help="包含预发布版")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--keep-draft", action="store_true", help="仅保存已校验的草稿，不公开发布")
    mode.add_argument("--publish", dest="keep_draft", action="store_false", help="校验通过后发布新镜像")
    parser.add_argument("--max-release-bytes", type=int, help="附件总量上限，0 表示不限制")
    parser.set_defaults(include_prereleases=None, keep_draft=None)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {SKILL_VERSION}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    render = subparsers.add_parser("render", help="把模板渲染为完整工作流")
    add_render_options(render)
    render.add_argument("--output", help="输出文件；省略时写到标准输出")
    render.set_defaults(handler=command_render)

    install = subparsers.add_parser("install", help="安装到本地 Fork 仓库")
    install.add_argument("--repo", required=True, help="本地 Fork 仓库目录")
    add_render_options(install)
    install.add_argument("--skip-git-check", action="store_true", help="允许写入非 Git 目录或跳过当前分支读取")
    install.add_argument("--force", action="store_true", help="覆盖已有且内容不同的工作流")
    install.set_defaults(handler=command_install)

    migrate = subparsers.add_parser(
        "migrate-release-title",
        help="校验旧自动镜像 Release 后，将其标题迁移为当前标准格式",
    )
    migrate.add_argument("--repo", required=True, help="目标 Fork 仓库 owner/repo")
    migrate.add_argument("--tag", required=True, help="要迁移的 Release tag")
    migrate.add_argument("--upstream", help="可选：显式指定上游 owner/repo；默认读取 Fork parent")
    migrate.add_argument("--apply", action="store_true", help="确认执行 PATCH；省略时只做 dry-run")
    migrate.set_defaults(handler=command_migrate_release_title)

    scan = subparsers.add_parser(
        "scan-legacy-titles",
        help="只读扫描目标仓库的全部 Release，列出可安全迁移的旧标题",
    )
    scan.add_argument("--repo", required=True, help="目标 Fork 仓库 owner/repo")
    scan.add_argument("--upstream", help="可选：显式指定上游 owner/repo；默认读取 Fork parent")
    scan.add_argument("--json", action="store_true", help="输出 JSON")
    scan.set_defaults(handler=command_scan_legacy_titles)

    check = subparsers.add_parser(
        "check-updates",
        help="检查某个账号下所有 Fork 的同步工作流版本",
    )
    check.add_argument("--owner", required=True, help="GitHub 用户名或组织名")
    check.add_argument("--only-with-workflow", action="store_true", help="忽略没有同步工作流的 Fork")
    check.add_argument("--ignore", help="逗号分隔的仓库名或 owner/repo，忽略这些 Fork")
    check.add_argument("--verify-config", action="store_true", help="额外校验 parent、Upstream-URL、分支和配置格式")
    check.add_argument("--json", action="store_true", help="输出 JSON")
    check.set_defaults(handler=command_check_updates)

    inventory = subparsers.add_parser("inventory", help="只读统计自动镜像 Release 的数量和占用空间")
    inventory.add_argument("--repo", required=True, help="目标 Fork 仓库 owner/repo")
    inventory.add_argument("--json", action="store_true", help="输出 JSON")
    inventory.set_defaults(handler=command_inventory)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except (OSError, UnicodeError, ValueError, RuntimeError) as error:
        print(f"错误：{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""生成或安装 github-fork-autosync 的同步工作流。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "skills" / "github-fork-autosync" / "references" / "sync-upstream.yml"
UPSTREAM_VALUE = "<OWNER>/<REPO>"
BRANCH_VALUE = "<DEFAULT_BRANCH>"
PRERELEASE_VALUE = "<INCLUDE_PRERELEASES>"
WORKFLOW_RELATIVE_PATH = Path(".github") / "workflows" / "sync-upstream.yml"
UPSTREAM_LINE = "      UPSTREAM: <OWNER>/<REPO>"
BRANCH_LINE = "      DEFAULT_BRANCH: <DEFAULT_BRANCH>"
PRERELEASE_LINE = "      INCLUDE_PRERELEASES: <INCLUDE_PRERELEASES>"
UPSTREAM_URL_LINE = "# Upstream-URL: __UPSTREAM_URL__"


def validate_inputs(upstream: str, branch: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", upstream):
        raise ValueError("上游仓库必须为 owner/repo 格式，例如 torvalds/linux")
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


def render_workflow(upstream: str, branch: str, include_prereleases: bool = True) -> str:
    validate_inputs(upstream, branch)
    template = TEMPLATE.read_text(encoding="utf-8")
    if (
        template.count(UPSTREAM_LINE) != 1
        or template.count(BRANCH_LINE) != 1
        or template.count(PRERELEASE_LINE) != 1
        or template.count(UPSTREAM_URL_LINE) != 1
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
        UPSTREAM_URL_LINE,
        f"# Upstream-URL: https://github.com/{upstream}",
    )
    if any(value in rendered for value in (UPSTREAM_VALUE, BRANCH_VALUE, PRERELEASE_VALUE)):
        raise RuntimeError("模板仍包含未替换的占位符")
    return rendered.replace("\r\n", "\n")


def write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def command_render(args: argparse.Namespace) -> int:
    rendered = render_workflow(args.upstream, args.branch, include_prereleases=not args.stable_only)
    if args.output:
        write_text_lf(Path(args.output), rendered)
        print(f"已生成 {args.output}")
    else:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(rendered)
    return 0


def command_install(args: argparse.Namespace) -> int:
    repository = Path(args.repo).resolve()
    if not repository.is_dir():
        raise ValueError(f"目标目录不存在：{repository}")
    destination = repository / WORKFLOW_RELATIVE_PATH
    rendered = render_workflow(args.upstream, args.branch, include_prereleases=not args.stable_only)

    if destination.exists():
        existing = destination.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        if existing == rendered:
            print(f"工作流已是最新版本：{destination}")
            return 0
        if not args.force:
            raise ValueError(f"{destination} 已存在且内容不同；确认要覆盖时请加 --force")

    write_text_lf(destination, rendered)
    print(f"已安装工作流：{destination}")
    print(f"上游：{args.upstream}；分支：{args.branch}")
    print("下一步：检查差异、提交并运行一次 Actions，然后查看日志与镜像清单。")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    render = subparsers.add_parser("render", help="把模板渲染为完整工作流")
    render.add_argument("--upstream", required=True, help="上游仓库 owner/repo")
    render.add_argument("--branch", default="main", help="要同步的分支，默认 main")
    render.add_argument("--stable-only", action="store_true", help="只镜像最新稳定版，跳过 prerelease")
    render.add_argument("--output", help="输出文件；省略时写到标准输出")
    render.set_defaults(handler=command_render)

    install = subparsers.add_parser("install", help="安装到本地 Fork 仓库")
    install.add_argument("--repo", required=True, help="本地 Fork 仓库目录")
    install.add_argument("--upstream", required=True, help="上游仓库 owner/repo")
    install.add_argument("--branch", default="main", help="要同步的分支，默认 main")
    install.add_argument("--stable-only", action="store_true", help="只镜像最新稳定版，跳过 prerelease")
    install.add_argument("--force", action="store_true", help="覆盖已有且内容不同的工作流")
    install.set_defaults(handler=command_install)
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

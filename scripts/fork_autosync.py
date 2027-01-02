#!/usr/bin/env python3
"""保留仓库根目录的 CLI 入口；独立安装的 Skill 自带完整实现。"""

from pathlib import Path
import runpy


if __name__ == "__main__":
    skill = Path(__file__).resolve().parents[1] / "skills" / "github-fork-autosync"
    runpy.run_path(str(skill / "scripts" / "fork_autosync.py"), run_name="__main__")

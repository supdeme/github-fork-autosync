from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = [
    ROOT / "README.md",
    ROOT / "skills" / "github-fork-autosync" / "SKILL.md",
    ROOT / "skills" / "github-fork-autosync" / "references" / "troubleshooting.md",
]
LINK_PATTERN = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


class DocumentationTests(unittest.TestCase):
    def test_relative_markdown_links_exist(self) -> None:
        for document in DOCUMENTS:
            text = document.read_text(encoding="utf-8")
            for target in LINK_PATTERN.findall(text):
                clean = target.split("#", 1)[0].strip("<>")
                if not clean or "://" in clean or clean.startswith("mailto:"):
                    continue
                with self.subTest(document=document.name, target=target):
                    self.assertTrue((document.parent / clean).resolve().exists())

    def test_obsolete_v1_and_broken_reference_wording_is_removed(self) -> None:
        combined = "\n".join(path.read_text(encoding="utf-8") for path in DOCUMENTS)
        for obsolete in (
            "不会强推。脚本用的是普通 merge",
            "Already up to date with upstream.",
            "Merge upstream main",
            "references/noncommercial-license.txt",
            "漏了必失败",
            "这是唯一原因",
            "文件名包含空格也不需要手动改名",
            "所以空格文件名安全",
            "上游已有同名附件但内容不同：以本次校验通过的上游内容为准，使用 `--clobber` 更新镜像附件。",
        ):
            with self.subTest(obsolete=obsolete):
                self.assertNotIn(obsolete, combined)

    def test_readme_states_real_scope(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("最新一个已发布 Release", readme)
        self.assertIn("完整上游提交历史", readme)
        self.assertIn("非 workflow 文件", readme)
        self.assertIn("fork-autosync-manifest.json", readme)


if __name__ == "__main__":
    unittest.main()

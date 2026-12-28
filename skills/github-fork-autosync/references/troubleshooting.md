# 排错手册

先读 Actions 中失败 step 的完整日志，再按错误处理。不要把绿色对勾当成业务验收。

## 配置与工作流注册

- `请先把 UPSTREAM 和 DEFAULT_BRANCH 的占位符替换为真实值`：把两处 `<...>` 换成上游与真实分支，尖括号一起删掉。
- `UPSTREAM 必须为 owner/repo 格式`：不要写完整 URL、自己的 Fork 或多余斜杠。
- Actions 左侧没有工作流：确认文件路径是 `.github/workflows/sync-upstream.yml`，且文件在 Fork 默认分支上。
- YAML 报无效：优先用 `scripts/fork_autosync.py install` 生成；手工粘贴若破坏缩进，用上传文件而不是网页编辑器键盘注入。
- 上游默认分支不是 `main`：改 `DEFAULT_BRANCH`；如果 Fork 默认分支不同，确保默认分支也有同一份工作流文件以完成注册。

## 源码同步

- `already up to date with upstream <SHA>`：文件树已一致，没有新提交；后面的 Release 检查会继续运行。
- `synced fork snapshot to upstream <SHA>`：已产生同步提交并推送。
- `403` / `permission denied`：先看哪一步被拒绝。工作流已显式申请 `contents: write`；检查组织是否限制写权限、仓库规则集/分支保护是否允许机器人直接 push，以及是否触碰 workflow 文件。
- `refusing to allow a GitHub App to create or update workflow`：提交中出现 workflow 变更。新版模板会保留 `.github/workflows`，出现此错应确认文件没有被手工改写或模板损坏。
- 本地文件消失：这是 v2 快照语义。除 `.github/workflows/` 外，本地改动不保留。恢复自己的改动用独立分支或仓库。

## Release 镜像

- `upstream has no published releases, skip mirroring`：上游没有已发布 Release，不要自行打包。
- `already mirrored and verified: <tag>`：目标附件与来源清单完整，且名称、大小、digest 已核对。
- `published verified mirror release: <tag>`：此前是新草稿或待修复发布，现已上传、验证并发布。
- `created draft mirror release` 后失败：保留草稿，修复网络/额度问题后重跑；工作流会找到同一标签继续上传。
- `上传后校验失败，保留草稿等待重试`：远端附件不齐、大小/digest 不符或 API 未返回 digest。不要手动点发布；重跑允许幂等覆盖。
- `存在非镜像附件`：镜像 Release 里有上游清单之外的文件。工作流不会删除它；让用户决定删除额外文件或改用手工维护的 Release。
- `上游附件 digest 与本地 SHA-256 不符`：下载内容损坏或上游元数据异常。任务会在创建草稿前失败，不要跳过校验。
- 同名上传 `422` / 配额错误：工作流会有限重试并最终失败；检查 Release 附件大小、总上传额度、网络与 GitHub 状态页。
- 目标只镜像最新一个已发布 Release。旧版本缺失是范围限制，不是镜像失败。

## Actions 触发与账号

- 手动 **Run workflow** 报 `Workflow details could not be loaded`：用 `gh run list` 或 REST API 核对是否真的生成 run；不要依赖不稳定的弹窗坐标反复点。
- 运行排队很久：顶部 concurrency 会把同仓库任务串行，等前一个上传结束。不要连续手动触发一堆相同任务。
- 60 天没有仓库活动后定时任务停了：上游恢复更新时到 Actions 手动运行一次；稳定不变的归档没有必要制造空提交保活。
- 上游 workflow 发失败邮件：Fork 保留了旧 CI/发布流程，任务可能缺密钥。检查并禁用不需要的上游 workflow，只保留本同步任务。
- Fork 无法改私有：按 GitHub 规则离开 Fork 网络或改用 Import；之后同步逻辑仍可运行，但页面不再有 Sync fork。

## 验收 API 提示

- 提交：查看 `GET /repos/<owner>/<repo>/commits?per_page=1`，确认同步提交消息与 `Upstream-Commit` 完整 SHA。
- 运行：查看 Actions runs API 的最新 run、conclusion、head SHA 和日志。
- Release：查看 releases API 的目标 tag、`draft`、附件名称、大小、`state` 和 `digest`。
- 清单：从 Release 下载 `fork-autosync-manifest.json`，对每个上游附件重新计算 SHA-256。
- 普通 contents API 可能短暂返回旧内容；不要把首次缓存结果当成提交失败并重复上传。

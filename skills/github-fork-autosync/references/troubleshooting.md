# 排错手册

先读 Actions 中失败 step 的完整日志，再按错误处理。不要把绿色对勾当成业务验收。

## 配置与工作流注册

- `不能可靠读取旧工作流`：先检查报错字段是否缺失、重复或格式损坏；明确原策略后再修正或显式传参。切勿用 `>` 重定向到原文件，避免丢失已有配置。
- 独立安装后找不到脚本：检查是否复制了整个技能目录，包括 `scripts/` 和 `references/`，从包含 `SKILL.md` 的目录执行命令。

- `请先把 UPSTREAM、DEFAULT_BRANCH、INCLUDE_PRERELEASES 和 MAX_RELEASE_BYTES 的占位符替换为真实值`：用脚本重新生成，或把四处 `<...>` 换成真实配置，尖括号一起删掉。
- `UPSTREAM 必须为 owner/repo 格式`：不要写完整 URL、自己的 Fork 或多余斜杠。
- `UPSTREAM 不能指向当前 Fork 仓库自身`：把配置改回真正的上游；不要通过关闭检查绕过。
- `INCLUDE_PRERELEASES 只能是 true 或 false`：只填写小写布尔字符串 `"true"`（包含预发布版）或 `"false"`（只选稳定版）。
- `MAX_RELEASE_BYTES 必须是非负整数`：填 `0` 表示不限制，或填字节数上限；不要写单位、负数或小数。
- `KEEP_DRAFT 只能是 true 或 false`：仅留草稿时填 `"true"`，校验后自动发布时填 `"false"`。升级前先核对原有模式。
- `分支名不能包含 GitHub Actions 表达式标记` 或 `分支名不是合法的 Git 引用`：使用 `fork_autosync.py install/render` 重新生成，不要手工放宽校验或把 `${{...}}` 写进配置。
- Actions 左侧没有工作流：确认文件路径是 `.github/workflows/sync-upstream.yml`，且文件在 Fork 默认分支上。
- YAML 报无效：优先用 `scripts/fork_autosync.py install` 生成；手工粘贴若破坏缩进，用上传文件而不是网页编辑器键盘注入。
- `# Upstream-URL: __UPSTREAM_URL__` 仍存在：手工安装时把整行替换为 `# Upstream-URL: https://github.com/owner/repo`，或用 `fork_autosync.py render/install` 重新生成。
- `github-fork-autosync-version: __VERSION__` 仍存在：手工安装时替换为当前版本，例如 `2.7.0`；`AUTOSYNC_VERSION: "__VERSION__"` 也要一起替换，或用脚本重新渲染。
- `目标目录不是 Git 仓库`：确认 `--repo` 指向 Fork 的 checkout，不要指向空目录；只生成/覆盖文件时可显式加 `--skip-git-check`。
- 上游默认分支不是 `main`：改 `DEFAULT_BRANCH`；如果 Fork 默认分支不同，确保默认分支也有同一份工作流文件以完成注册。

## 源码同步

- `already up to date with upstream <SHA>`：文件树已一致，没有新提交；后面的 Release 检查会继续运行。
- `synced fork snapshot to upstream <SHA>`：已产生同步提交并推送。
- `Fork 的工作流目录未能原样保留`：检查上下游的 `.github/workflows/` 路径和 Git 输出。不要跳过校验或直接提交工作区。
- `403` / `permission denied`：先看哪一步被拒绝。工作流已显式申请 `contents: write`；检查组织是否限制写权限、仓库规则集/分支保护是否允许机器人直接 push，以及是否触碰 workflow 文件。
- `refusing to allow a GitHub App to create or update workflow`：提交中出现 workflow 变更。新版模板会保留 `.github/workflows`，出现此错应确认文件没有被手工改写或模板损坏。
- 本地文件消失：这是 v2 快照语义。除 `.github/workflows/` 外，本地改动不保留。恢复自己的改动用独立分支或仓库。

## Release 镜像

- `上游附件尚未上传完成`：待上游发布者传完附件再运行。
- `草稿上传中断`：重试前会回查草稿，只传缺失或校验不符的文件。若有人已发布该草稿，工作流停止上传。
- `上游附件已验证，仅核对并刷新来源清单`：原始附件 SHA-256 已匹配，仅清单需要进一步处理。

- `upstream has no published releases, skip mirroring`：上游没有已发布 Release，不要自行打包。
- `already mirrored and verified: <tag>`：目标附件与来源清单完整，且名称、大小、digest 已核对。
- `API SHA-256; no download`：两端元数据和清单摘要已匹配，这次没有重复下载。
- `draft mirror verified: <tag>`：仅草稿模式成功。用具有推送权限的账号在 Releases 列表核对 `draft: true` 和清单，不要用公开的按标签查询接口找草稿。
- `published verified mirror release: <tag>`：此前是新草稿或待修复发布，现已上传、验证并发布。
- `created draft mirror release` 后失败：保留草稿，修复网络/额度问题后重跑；工作流会找到同一标签继续上传。
- `创建草稿返回错误，但目标 Release 已存在`：这是对“服务端已创建、响应丢失”的自动恢复，继续查看后续附件校验结果即可。
- `目标 Release 暂未出现在列表中`：GitHub 列表 API 的最终一致性延迟。工作流会以 2、4、8 秒递增间隔最多重查 6 次；只要 Release 随后可见就会继续，不要因首次查询为空而手工重复创建。
- `查询目标 Release 暂时失败`：轮询窗口内出现临时网络错误或 5xx，工作流会继续重试；连续耗尽重试才失败。
- `创建草稿返回错误后，目标 Release 已被发布或状态发生变化` 或 `创建草稿后目标 Release 已不再是草稿`：草稿在恢复窗口内被发布。重新运行工作流，让已发布镜像走无损校验和增量补齐，不要手工回退到覆盖上传。
- `拒绝不安全的 Release 标签`：上游标签以 `-` 开头或含控制字符。不要通过拼接 `gh` 参数绕过，应停止镜像并人工审查上游。
- `拒绝接管`：可能是同 tag 的人工 Release，或切换了 `KEEP_DRAFT`。先确认归属和原有模式；不要改标题绕过检查。
- `已发布镜像缺少 ... 个上游附件，仅增量补齐，不使用 --clobber`：这是正常的无损修复路径，只会上传缺失的上游附件。若上传响应丢失或批次部分成功，日志会出现 `只重试仍缺失的 ... 个附件`；已经成功的附件不会被重复提交。
- `已发布镜像的来源清单缺失或过期，只刷新生成清单`：上游只改了标题、说明或预发布标记，或旧镜像缺少清单。`--clobber` 仅作用于工具生成的 `fork-autosync-manifest.json`，不会覆盖任何上游附件。
- `增量上传后发现同名附件状态不一致，拒绝覆盖`：增量上传失败后回读发现同名附件不完整或摘要异常。保留现场并人工检查，不要改成 `--clobber` 重跑。
- `已发布镜像与上游不一致，拒绝自动覆盖`：已有附件大小、状态或哈希异常。保留现场并人工比对。
- `已发布镜像与上游不一致，拒绝自动覆盖`：先确认上游是否真的在同 tag 下替换了附件。确认后在 Actions 手动 Run workflow，给 `confirm_replace_published_assets` 输入精确值 `REPLACE_PUBLISHED_ASSETS`；错字或 `true` 都不会触发覆盖。
- `replaced ... explicitly confirmed upstream files`：显式确认修复已执行；工作流仍会核对最终附件 digest 并刷新 manifest。
- `上游 Release 在下载期间发生变化`：下载前后读取到的 Release/附件 ID、大小、状态或 digest 不同。直接重跑即可；不要删除已下载临时目录或复用旧 manifest，工作流会重新获取一致快照。
- `runner 可用磁盘不足`：附件总量加 256 MiB 安全预留超过 runner 可用空间。换用更大 runner、减少单个 Release 附件，或在下载前人工评估；不要删除安全预留后硬跑。
- `超过 MAX_RELEASE_BYTES=... 上限`：这是配置的显式容量策略，不是下载损坏。调高上限或保持跳过；不要通过删除附件绕过。
- `GitHub PATCH 响应未确认 prerelease 状态`：更新 channel 元数据的响应与预期不一致。检查 Release 当前 prerelease 标记后重跑，不要仅凭旧列表判断 PATCH 未生效。
- `updated published mirror release metadata`：附件校验通过后已把已发布镜像的 `prerelease` / `make_latest` 同步到上游状态，这是正常的元数据修复。
- `上传后校验失败，保留草稿等待重试`：远端附件不齐、大小/digest 不符或 API 未返回 digest。不要手动点发布；重跑允许幂等覆盖。
- `存在非镜像附件`：镜像 Release 里有上游清单之外的文件。工作流不会删除它；让用户决定删除额外文件或改用手工维护的 Release。
- `上游附件 digest 与本地 SHA-256 不符`：下载内容损坏或上游元数据异常。任务会在创建草稿前失败，不要跳过校验。
- 同名上传 `422` / 配额错误：工作流会有限重试并最终失败；检查 Release 附件大小、总上传额度、网络与 GitHub 状态页。
- 目标只镜像最新一个已发布 Release。旧版本缺失是范围限制，不是镜像失败。

## Actions 触发与账号

- `refusing to allow an OAuth App to create or update workflow ... without workflow scope`：本机 `gh` Token 只有 `repo` scope。执行 `gh auth refresh -h github.com -s workflow`，重新确认 `gh auth status` 后重试；GitHub App/PAT 则需要 Contents 与 Workflows 写权限。
- `Actions has been disabled for this repository`（HTTP 422），但 `actions/permissions` 仍显示 `enabled: true`、workflow 显示 `active`：这是 GitHub 在公共 Fork 上设置的独立 Fork 级禁用。先在 Actions 页面禁用所有不需要的继承工作流，只保留 `Sync fork with upstream`，再由仓库所有者点击 “I understand my workflows, go ahead and re-enable them”。该状态不能被 permissions API 清除，不要反复 PUT 权限或重复派发。
- 手动 **Run workflow** 报 `Workflow details could not be loaded`：用 `gh run list` 或 REST API 核对是否真的生成 run；不要依赖不稳定的弹窗坐标反复点。
- 运行排队很久：顶部 concurrency 会把同仓库任务串行，等前一个上传结束。不要连续手动触发一堆相同任务。
- 60 天没有仓库活动后定时任务停了：到 Actions 检查状态，先重新启用已停用的工作流，再手动运行验证，无需制造空提交保活。
- 上游 workflow 发失败邮件：Fork 保留了旧 CI/发布流程，任务可能缺密钥。检查并禁用不需要的上游 workflow，只保留本同步任务。
- Fork 无法改私有：按 GitHub 规则离开 Fork 网络或改用 Import；之后同步逻辑仍可运行，但页面不再有 Sync fork。

## 旧镜像标题迁移

- 先运行 `python scripts/fork_autosync.py migrate-release-title --repo owner/repo --tag TAG`。没有 `--apply` 时只打印旧标题、标准标题和校验结果，不修改 GitHub。
- 该命令只接受已知旧后缀 `（镜像备份）`、`(mirror)`，并要求旧标题匹配上游标题、上游仓库名或目标仓库名，Release 说明包含上游 `owner/repo` 与镜像来源词。
- 它要求上游附件全部存在、大小一致、可用的 digest 一致，且目标没有除 `fork-autosync-manifest.json` 外的额外附件；草稿、人工 Release、缺附件或摘要异常都会被拒绝。
- 校验通过并人工确认 dry-run 输出后加 `--apply`。命令只 PATCH 标题，不改附件、说明、tag 或发布状态。
- `scan-legacy-titles --repo owner/repo` 只读列出整个仓库的 current / migratable / blocked；支持 `--json`。

## 版本巡检

- `audit` 退出码 1：先打开报告中异常行的运行链接。若无记录，检查默认分支、工作流是否启用和运行记录是否过期。若查询失败，在本地用 `--repos 仓库名 --json` 读取具体原因。
- `upgrade` 默认预览。`skipped` 表示未写入，请核对原因；自定义定时、额外步骤和非标准注释都需人工合并。遇到 HTTP 409、连接中断或 `unverified`，先检查远端最新提交和工作流，避免重复写入。

- `fork_autosync.py --version` 与工作流头部版本应一致；无文件显示 `missing`，有文件但无版本标记显示 `legacy`。
- `check-updates --owner <账号>` 只读扫描所有 Fork；退出码 1 表示至少一个仓库需处理或未能完成查询，请查看具体状态。
- `check-updates` 的 `query_error` 表示 API 查询未成功或上游资料不完整；`config_drift` 表示版本已是当前或更高，但上游、分支、配置格式或 `AUTOSYNC_VERSION` 与预期不符，可用 `--only-with-workflow`、`--ignore` 缩小范围。
- `inventory --repo owner/repo` 只读统计自动镜像 Release 占用；它不会执行清理或删除。

## 验收 API 提示

- 提交：查看 `GET /repos/<owner>/<repo>/commits?per_page=1`，确认同步提交消息与 `Upstream-Commit` 完整 SHA。
- 运行：查看 Actions runs API 的最新 run、conclusion、head SHA 和日志。
- Release：查看 releases API 的目标 tag、`draft`、附件名称、大小、`state` 和 `digest`。
- 清单：从 Release 下载 `fork-autosync-manifest.json`，对每个上游附件重新计算 SHA-256。
- 普通 contents API 可能短暂返回旧内容；不要把首次缓存结果当成提交失败并重复上传。

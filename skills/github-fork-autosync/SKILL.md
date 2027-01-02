---
name: github-fork-autosync
description: 把公开 GitHub 上游仓库 Fork 到请求者账号，安装每日源码同步和最新 Release 镜像；适用于自动跟随上游、验证安装包、只存草稿、巡检 Fork 同步失败和上游状态、检查版本或批量升级同步工作流。
---

# GitHub Fork 自动同步 v2.7.0

目标：让请求者账号下有一个能独立使用、每日跟随上游默认分支、并备份上游最新已发布 Release 的 Fork。

唯一事实来源：

- 工作流模板：`references/sync-upstream.yml`
- 安装工具：本技能目录下的 `scripts/fork_autosync.py`，命令以本目录为起点，使用 Python 3.10+
- 完整指南：[仓库 README](https://github.com/supdeme/github-fork-autosync#readme)
- 排错：`references/troubleshooting.md`

不要从旧聊天记录或 README 历史版本复制 YAML；始终读取当前模板。只要求巡检时直接使用第 9 节的只读命令，无需创建 Fork、安装或修改任何工作流。

## 1. 先确认范围

这个技能覆盖：

- 同步一个指定分支的文件树，通常为 `main`；
- 保留 Fork 自己的 `.github/workflows/`；
- 镜像上游最新一个已发布 Release 的全部附件；
- 给镜像增加 `fork-autosync-manifest.json` 来源与校验清单。

它不覆盖：所有旧 Release、所有分支、完整上游提交历史、Git LFS、子模块、Wiki、Issues、Packages、Actions artifacts。Fork 中同名标签会指向 Fork 的同步提交，不保证等于上游标签 commit。

向用户汇报时称其为“可持续使用的最新源码快照与最新版 Release 备份”，不要声称完整归档整个仓库。

## 2. 预检

按顺序确认：

1. 上游 URL 可访问且公开：`https://github.com/<upstream-owner>/<upstream-repo>`。
2. 请求者已登录 GitHub；CLI 路径下 `gh auth status` 成功，并确认 Token scopes 包含 `workflow`。缺少时先执行 `gh auth refresh -h github.com -s workflow`；GitHub App/PAT 路径检查 Contents 与 Workflows 写权限。
3. 目标仓库是否已存在。已存在时先确认它是否同一上游的 Fork，避免重复创建。
4. 上游默认分支名；不能默认假设一定叫 `main`。
5. 上游是否有已发布 Release。Fork 页不继承 Release，因此必须查上游，不能用 Fork 的 Releases 判断。
6. 上游 `.github/workflows/` 下有哪些工作流；提醒用户 Fork 会保留这些文件，可能被事件继续触发。
7. 确认目标 Fork 没有 GitHub 级 “Workflows on this fork have been disabled” 状态。不要只相信 `actions/permissions.enabled == true`；若手动派发返回 HTTP 422 `Actions has been disabled for this repository`，按排错手册让仓库所有者在网页重新启用。

## 3. 创建真正的 Fork

优先走 GitHub UI 或 `gh repo fork <上游> --clone=false`。验证 Fork 页面出现 `forked from` 与 `Sync fork`。

创建完成后把原库信息固化到 Fork 内：脚本生成的工作流头部会写入 `# Upstream-URL: https://github.com/<owner>/<repo>`，并在 `UPSTREAM` 配置中保留 `owner/repo`。不要只依赖 GitHub 的 Fork 关系或页面文字，因为改名、转私有、Import 或离开 Fork 网络后这些信息可能消失。

只在 Fork 被禁用或不可用时走 `https://github.com/new/import`：它没有 Fork 关系、描述和话题，也不能继承 Release 附件。Import 后同步仍依赖同一份 Actions 模板。

## 4. 安装工作流

优先使用脚本，避免手工替换错角色：

```text
python scripts/fork_autosync.py install --repo <本地 Fork 目录> --upstream <上游 owner/repo> --branch <分支>
```

脚本只写本地文件，不自动 commit 或 push。`install` 默认确认目标是 Git 仓库并打印当前分支，纯文件目录可显式加 `--skip-git-check`。它会按 Git 规则校验分支名，拒绝以 `-` 开头、非法引用以及包含 `${{`/`}}` 的 Actions 表达式注入，并用 YAML 双引号写入字符串配置；生成文件头部还会记录完整 `Upstream-URL` 与 `github-fork-autosync-version`。默认镜像最新已发布 Release（含 prerelease）；传入 `--stable-only` 时写入 `INCLUDE_PRERELEASES: "false"`，只选择最新稳定版；`--max-release-bytes` 可设置附件总量上限。现有 workflow 内容不同且未传 `--force` 时它会拒绝覆盖。

若目标是保留未公开的备份，使用 `install/render --keep-draft`。先确认允许保存附件；草稿存在 GitHub 上，有推送权限的用户可以访问。仅草稿模式和默认发布模式使用独立标题，不能相互接管。升级已有配置时用 `install --force` 或 `render --output <已有文件>`，不传选项会继承分支、是否包含预发布版、容量上限和草稿模式。不要用 shell 重定向覆盖旧文件。只有明确要求改变原策略时才用 `--publish`、`--include-prereleases` 或其他覆盖参数。

也可以 `render --upstream ... --branch ...` 输出到标准输出。纯浏览器用户手动复制模板到 `.github/workflows/sync-upstream.yml`。替换四个占位值，按需修改已有的 KEEP_DRAFT：

```yaml
UPSTREAM: "owner/repo"
DEFAULT_BRANCH: "main"
INCLUDE_PRERELEASES: "true"  # false：只镜像最新稳定版，跳过 prerelease
MAX_RELEASE_BYTES: 0         # 0 不限制；否则附件总量超过上限时下载前失败
KEEP_DRAFT: "false"          # true：校验成功后保留草稿，不公开发布
```

必须是上游 owner/repo，不能填请求者自己；工作流运行时还会用 `GITHUB_REPOSITORY` 做强校验并拒绝自指。工作流文件必须在 Fork 默认分支上才会被注册。

手动复制模板时还必须把 `# Upstream-URL: __UPSTREAM_URL__` 替换为 `# Upstream-URL: https://github.com/owner/repo`，并把两处 `__VERSION__`（文件头注释和 `AUTOSYNC_VERSION`）替换为当前 skill 版本；脚本 `render/install` 会自动生成这些值。

## 5. 权限、令牌与安全

- 模板顶层只申请 `contents: write`，其余权限自动为 `none`；使用临时 `GITHUB_TOKEN`（模板里的 `github.token`）。
- 不要把个人 PAT、密码或 OAuth token 写入仓库或日志。
- GitHub 会按 workflow 里的 `permissions` 调整令牌；不要声称“不修改仓库默认 Workflow permissions 就必然失败”。若推送被拒绝，按日志区分组织限制、分支保护、规则集、默认权限和 workflow 文件权限。
- `GITHUB_TOKEN` 不能无权限修改 `.github/workflows/`；v2 的设计是保留 Fork 自己的 workflow 目录，不要建议伪造 `workflows: write`。
- 本机 `gh` 通过 HTTPS 推送 workflow 文件时，OAuth Token 需要 `repo` 与 `workflow` scope。不要把 scope 错误误判为分支保护；缺少时提示用户执行 `gh auth refresh -h github.com -s workflow` 后重试。
- 同步只抓取上游 Git 对象和 Release 附件，不执行下载的附件。上游源码本身仍是不可信输入。
- 上游 Release 标签也按不可信输入处理：以 `-` 开头或含控制字符时拒绝；调用 `gh` 时标志放在位置参数前，并显式插入 `--`，防止标签被解析成命令行选项。
- `actions/checkout` 固定到完整 commit SHA，不跟随可变的 major 标签。
- Fork 创建时已有的上游 CI、发布、签名流程可能继续被事件触发。建议在首次同步前检查 Actions 并禁用不用的上游工作流，只保留 `Sync fork with upstream`。禁用只影响未来运行，已有排队任务需要单独查看。
- 部分公共 Fork 会被 GitHub 自动禁用整个 Actions。权限 API 仍可能返回已启用，但网页显示禁用提示，dispatch 返回 422。先禁用无关继承工作流，再让仓库所有者到 Fork 的 Actions 页面点击 “I understand my workflows, go ahead and re-enable them”；不要反复切换 permissions API。

## 6. 源码同步语义

模板每天 UTC `03:17`（北京 `11:17`）和 `workflow_dispatch` 运行。它先检查占位符，再以 `fetch-depth: 1` checkout Fork 要同步的分支。

同步步骤：

1. `git fetch --no-tags --depth=1 upstream "refs/heads/$DEFAULT_BRANCH"`；
2. 保存 Fork 旧 `HEAD` 与上游 `FETCH_HEAD`；
3. 用 `git read-tree` 只把上游快照写入索引，不暂存运行器生成的本地文件；
4. 工作流不同时从 Fork 旧 `HEAD` 恢复到索引，并验证整个 `.github/workflows` 没有暂存差异；失败立即停止；
5. 无暂存变化时输出 `already up to date with upstream <完整 SHA>` 并结束当前 step；
6. 有变化时创建 `chore(sync): align with upstream <短 SHA>`，提交正文含 `Upstream-Repository` 与完整 `Upstream-Commit`，再普通 fast-forward push。

必须主动告知的后果：

- 除 `.github/workflows/` 外的任何 Fork 本地改动会被覆盖或删除；
- 没有 merge 冲突可以保留本地修改；
- 上游 workflow 的更新、修复与安全补丁不会跟进；
- 只同步一个配置分支；上游历史不会按 commit 原样进入 Fork。

顶部 `concurrency` 将同仓库运行串行且不取消正在进行的任务；job `timeout-minutes: 120`。

## 7. Release 镜像语义

模板用内嵌 Python 3 与 runner 预装的 `gh` 完成事务式镜像：

1. 查询上游符合策略的最新一个**已发布** Release；草稿不算。`INCLUDE_PRERELEASES: "true"` 时包含 prerelease；为 `"false"` 时按 GitHub 列表顺序选择最新的非 prerelease 稳定版。没有候选时输出跳过信息，不自行打包。
2. 取该 Release 全部分页附件，先校验附件名非空、无路径分隔符、无重复且不与生成清单冲突，并核算附件总大小。若 `MAX_RELEASE_BYTES > 0`，超过上限时在下载前失败；若两端所有原始附件的名称、大小、已上传状态和 SHA-256 均一致，可跳过下载，独立核对清单并按需刷新。已发布版仍检查预发布标记。需要下载时要求 runner 可用空间大于“附件总量 + 256 MiB”。随后用 `gh release download` 下载并核对本地文件集合与 API 列表一致。
3. 逐项核对文件存在、大小和本地 SHA-256；若上游 API 有 `digest`，必须与本地一致。
4. 下载后重新读取同一 Release ID 与附件列表，比较 Release ID、tag 以及附件 ID、name、size、state、digest 快照；任一变化都放弃本次运行，避免拼接不同时间点的元数据与文件。
5. 生成确定性的 `fork-autosync-manifest.json`，包含生成器名与版本、来源仓库、Release ID、标签、标题、URL、发布时间、预发布标志、上游说明、各附件大小和 SHA-256。不得加入当前时间戳，否则每次运行都会改变 digest。
6. 目标无同名 Release 时先创建草稿；创建命令报错但服务端可能已经成功时，按 tag 回查。等待草稿可见时只读取最近一页 `releases?per_page=100`，按 2、4、8 秒递增间隔最多重查 6 次，不再分页读取全部历史。GitHub 的 `/releases/tags/{tag}` 不返回草稿，不要用它替代该等待；等待期间的临时网络错误或 5xx 会继续利用剩余重试窗口。只有回查仍是草稿才继续；若已被并发发布则停止并要求重跑，让已发布镜像走无损校验路径。默认发布模式下，已有同 tag Release 的标题必须严格匹配“上游仓库名 + tag +（自动镜像备份）”，或旧版“上游仓库名 + tag +（镜像备份）”。仅草稿模式只认“上游仓库名 + tag +（仅草稿备份）”且未发布的草稿。其他情况拒绝接管。
7. 草稿每批最多 8 个文件。每批和重试前按 ID 回查，确认标签、归属及草稿状态，仅对缺失或校验不通过的文件使用 `--clobber`。附件名直接采用 GitHub API 返回的规范化名称；`gh` 用参数数组调用，不拼 shell。GitHub 会把空格规范化为点，不要承诺保留本地原始空格文件名。
8. 上传后用远端附件元数据核对名称、大小和上传状态。草稿缺少可核对 API digest 时不得发布，保留草稿等下次重试；已发布镜像允许保留缺少 API digest 的旧附件，改由最终回读计算 SHA-256。
9. 已发布镜像只对缺失的上游附件做无 `--clobber` 增量上传。一次上传报错后重新读取远端，只把仍标记为缺失的文件加入下一次重试；已经成功的附件不再重复提交，发现同名但状态或摘要异常的附件则停止。
10. `fork-autosync-manifest.json` 是生成的元数据文件，与上游附件分开处理。上游标题、说明或预发布标记变化导致清单过期时，可以只用 `--clobber` 刷新这份清单。已发布上游附件默认不走该覆盖路径；只有 workflow_dispatch 输入精确等于 `REPLACE_PUBLISHED_ASSETS` 时才允许覆盖变化/缺失的预期附件，额外附件仍拒绝。
11. 仅草稿模式在校验通过后输出 `draft mirror verified`，不发布。默认模式全部通过才用 GitHub API 把草稿发布；稳定版标为 latest，预发布版保持 prerelease。上传完成后先删除上游暂存目录，再按需回读，避免同时保留两倍大附件。
12. 发布后再次核对；若平台没返回 digest，则下载镜像附件重新计算 SHA-256。若已发布目标的 prerelease 状态与上游不同，在附件校验通过后 PATCH `prerelease` 与 `make_latest`，直接验证 PATCH 响应中的状态，不再立即依赖可能滞后的列表读取。

已有完整发布镜像输出 `already mirrored and verified: <tag>`。新发布或修复后输出 `published verified mirror release: <tag>` / `mirror verified: <tag>`。

冲突策略：

- 目标存在上游没有的额外附件时任务失败，不自动删除用户文件。
- 同 tag 的人工 Release 不允许被接管或改写。
- 草稿内的同名附件可以安全覆盖；已发布镜像中的上游附件默认只报告。确认上游同 tag 替换后，可显式输入 `REPLACE_PUBLISHED_ASSETS`，只覆盖变化/缺失的预期附件；工具生成的来源清单不清时只刷新清单本身。
- 只镜像运行当天最新一个已发布 Release，不补更早版本；不重新打包、不构造上游没有的附件。
- 已经创建的历史镜像默认永久保留，不自动删除；观察到的版本集合可能不连续。需要“只保留最近 N 个”时必须使用独立、显式的清理策略。
- 清单是额外元数据附件，汇报时不要把目标附件总数说成与上游完全相同；应说“上游附件全部原样保留，另加一个来源清单”。

## 8. 验收：只相信 API 与日志

不得用“页面看起来成功”或只有绿色对勾下结论。

- 配置：日志出现 `Validate configuration` 通过。
- 源码：出现 `already up to date with upstream <完整 SHA>` 或 `synced fork snapshot to upstream <完整 SHA>`；必要时用 commits API 核对同步提交与完整 upstream SHA trailers。
- 权限：push 没有 403/422，或明确识别为分支规则/组织限制。
- Release：核对 `already mirrored and verified`、`published verified mirror release`、`mirror verified` 之一，或在仅草稿模式核对 `draft mirror verified` 和 `draft: true`。上游没有符合条件的版本时确认跳过日志；失败时任务必须是红色，并保留草稿或明确报错。
- 清单：从目标 Release 下载 `fork-autosync-manifest.json`，逐项核对上游附件的名称、大小、`sha256`；目标若还有额外附件，应只有这份清单。
- 若目标是严格匹配旧版镜像标题且只缺附件的 Release，首次升级运行会用无 `--clobber` 的增量上传补齐缺失的上游附件，并按需刷新生成清单；若缺少 API digest，最终回读验证。出现上游附件内容不符或额外附件错误时，交给用户决定如何处理，不静默删除或覆盖。

API 读取最近一次 workflow run/commit 时注意缓存；普通 contents API 可能短暂返回旧内容，优先看 commits/runs API 或带缓存破坏参数的 raw 内容。

## 9. 升级与排错

从旧版升级时，先核对原配置并使用第 4 节的命令重新生成 `.github/workflows/sync-upstream.yml`。自定义步骤或定时需单独比对并保留；不要只改版本号。第一次运行会核对标题标记，只对已发布镜像做无损增量补齐；人工 Release 或内容冲突会失败并等待人工处理。

排错时读 `references/troubleshooting.md`，并遵循：

- 先看具体失败 step 和 `::error::`，不要只依据图标。
- 上传失败不要手工创建“已发布”空 Release；删除遗留草稿前先获得用户确认。
- 旧版 `gh release create` 先发布后下载的流程已废弃，不要回退。
- 如果 GitHub 页面 Run workflow 加载异常，优先用 API 核对是否真的生成 run；不要反复坐标点击或连续触发多个任务。
- 60 天无活动可能暂停公开仓库定时任务；先检查是否需要重新启用，再手动运行验证，不为了保活制造空提交。

旧版或定制版工作流生成的标题格式不匹配时，不要放宽运行时归属检查。先运行 `python scripts/fork_autosync.py migrate-release-title --repo owner/repo --tag TAG` 做 dry-run；它会验证已知旧标题、原库来源说明以及附件集合/大小/digest。确认无误后加 `--apply` 才会修改标题。

先只读扫描整个 Fork 的可迁移项：

```text
python scripts/fork_autosync.py scan-legacy-titles --repo owner/repo
```

### 巡检与批量升级

1. `python scripts/fork_autosync.py audit --owner <账号> --public-only` 只读检查公开 Fork。报告优先列出失败、停用、超时或配置异常，并区分上游归档与长期无推送；不要把无推送说成停更。去掉 `--public-only` 可能包含私有仓库，报告不要公开。部署日常巡检见仓库 README。
2. 需要升级时用 `python scripts/fork_autosync.py upgrade --owner <账号> --repos a,b --json` 预览。核对上游、分支、预发布、容量、草稿设置与实际授权范围。定制或无法识别的旧模板不自动覆盖。
3. 已授权升级时，只对确认的 `ready` 仓库用相同命令加 `--apply`。只写当前用户的公开 Fork。按仓库汇报 `updated` 的提交链接和跳过原因。若为 `failed` 或 `unverified`，先读远端状态，不盲目重试。最后再巡检，区分提交验证与新版工作流实际运行结果。

- `python scripts/fork_autosync.py --version` 显示 CLI/skill 版本；工作流头部 `# github-fork-autosync-version:` 使用同一常量。
- `python scripts/fork_autosync.py check-updates --owner <账号>` 只读检查 Fork，区分 current、outdated、newer_than_cli、missing、legacy、config_drift、query_error；`--only-with-workflow`、`--ignore` 可筛选，`--verify-config` 额外校验 parent、Upstream-URL、分支、配置格式和运行版本。查不到上游资料时为 `query_error`，不能算作通过。
- `python scripts/fork_autosync.py inventory --repo owner/repo` 只读统计自动镜像版本的附件数量、占用空间和 manifest 状态；不会删除任何 Release。
- 对需要保留定制内容的工作流，单独 render、检查差异并合并，不能只改版本注释。

## 10. 授权边界

本技能自身代码采用随技能附带的 `LICENSE` 的 **非商业使用许可 1.0**。它是 source-available，不是 OSI 开源许可；再分发需保留 LICENSE 与版权声明，商业使用需另行书面许可。

Fork 来的第三方源码和二进制继续遵循各自上游许可证。不要擅自改上游 LICENSE，也不要在未确认再分发权的情况下公开分发受限二进制。若连备份都不允许，不要复制附件。用户自己原创仓库若明确要求相同非商业策略，直接复用随附 LICENSE；不再引用已删除的旧模板路径。

## 11. 向用户汇报

结论先行，给出：

1. 上游与目标仓库链接、Fork 路线；
2. 安装或升级的是哪个版本、配置的上游和分支；
3. 最近一次验收证据：源码同步日志、提交、Release 镜像与清单校验结果；
4. 实际备份范围，以及仍存在的限制：只一个分支、只最新 Release、非 workflow 改动随上游覆盖、旧 workflow 不更新、长期定时任务可能暂停。

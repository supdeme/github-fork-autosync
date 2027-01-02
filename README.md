# GitHub Fork 自动同步器 v2.7.0

把别人的 GitHub 仓库复制到自己账号下，每天跟随上游默认分支，并把上游最新一个已发布 Release 的附件原样备份到自己仓库。

它保存的是一个**可持续使用的源码快照和最新版安装包**，适合担心原作者删库、改私有或关闭下载的场景。

## 作为 Skill 使用

把 [skills/github-fork-autosync](skills/github-fork-autosync) 整个目录复制到个人或项目的 `.agents/skills/` 中。目录内已包含脚本、模板、排错手册和许可文件，不需要再复制仓库外层的脚本。重新打开会话后可以这样说：

- `$github-fork-autosync 把 owner/repo Fork 到我的账号，每天跟踪默认分支，安装包只备份成草稿，运行一次并核对清单。`
- `$github-fork-autosync 检查我的 Fork 同步配置和版本，只列出有问题的仓库，不改任何文件。`
- `$github-fork-autosync 巡检我的 Fork，列出同步失败、版本落后和上游已归档的仓库，预览可批量升级的范围。`

若使用命令行，以下命令既可以在仓库根目录运行，也可在独立的技能目录运行。

## 它实际覆盖什么

- 同步你指定的一个分支，通常是 `main`，让文件树与上游该分支一致。
- 保留 Fork 自己的 `.github/workflows/`，避免被 `GITHUB_TOKEN` 的 workflow 修改限制卡住。
- 镜像上游最新一个已发布 Release 的全部附件；没有 Release 就跳过。
- 为镜像 Release 额外保存 `fork-autosync-manifest.json`，记录生成器版本、上游仓库、Release ID、标签、发布时间、原始说明、附件大小和 SHA-256。

它**不会**自动备份所有旧 Release、所有分支、完整上游提交历史、Git LFS 对象、子模块、Wiki、Issues、Packages 或 Actions artifacts。Fork 中创建的同名标签指向 Fork 自己的同步提交，不等同于上游标签指向的 commit。

## 同步时会发生什么

每天 UTC `03:17`（北京时间 `11:17`）以及手动触发时运行一次：

1. 在 Git 暂存区组装上游快照，核对 Fork 的工作流目录与同步前完全一致。校验失败就停止，不提交运行器里的临时文件。
2. 除 `.github/workflows/` 外，非 workflow 文件以**上游版本为准**：上游改了会覆盖，上游删了也会删除。
3. 检查上游最新已发布 Release。两端所有原始附件的名称、大小、状态和 SHA-256 都吻合时，跳过下载；仅版本号或说明变化时只更新清单。首次备份或无法确认时，下载上游附件并计算 SHA-256，核对上游提供的摘要。
4. 新镜像先创建为**草稿**，分批上传附件和来源清单，再从 GitHub API 核对文件名、大小、状态和 digest。
5. 默认校验通过后发布；启用 `--keep-draft` 时只保留已校验的草稿。中途失败时保留草稿，下一次运行可继续补齐。
6. 上传数量没有硬编码，附件名直接采用 GitHub API 的规范化结果；调用 `gh` 时使用参数数组，不拼接 shell 命令。GitHub 上传时会把空格替换成点，镜像不依赖本地原始文件名。

因此这里没有传统 merge 冲突，因为 Fork 不是拿来保留本地修改的。想长期保存自己的改动，请另建分支或仓库，或向上游提交 Pull Request。

## 第一步：创建真正的 Fork

1. 登录 GitHub，打开上游仓库。
2. 点页面右上方的 **Fork**，Owner 选自己，Repository name 一般保持原名，再点 **Create fork**。
3. 成功后自己仓库页应出现 `forked from <上游>` 和 **Sync fork** 按钮。

只有 Fork 不可用时才用 `https://github.com/new/import`。Import 不带 Fork 关系、描述和话题，也不会复制 Release 附件；后续仍可用同一份同步工作流，但只能依赖脚本。

## 第二步：安装同步工作流

下面命令二选一。

### 方式 A：用脚本生成并安装

需要 Python 3.10 或更高版本。把本仓库克隆到本地后，在它的目录执行：

```powershell
python scripts/fork_autosync.py install `
  --repo C:\path\to\your-fork `
  --upstream 原作者/原仓库 `
  --branch main
```

脚本会把模板写入目标仓库的 `.github/workflows/sync-upstream.yml`。已有同名文件且内容不同时不会擅自覆盖，确认后加 `--force`。

**升级已有工作流**时，使用 `install --force` 或 `render --output <已有文件>`。未指定的分支、版本筛选、附件总量上限和草稿模式会沿用旧配置。手写的步骤、定时和其他改动不会合并，提交前请检查差异。直接用 `>` 重定向到旧文件会先把它清空，无法继承设置。

```sh
python scripts/fork_autosync.py install --repo ../my-fork --upstream owner/repo --force
git -C ../my-fork diff -- .github/workflows/sync-upstream.yml
```

要主动改变策略，请使用 `--keep-draft` / `--publish`、`--stable-only` / `--include-prereleases`、`--max-release-bytes 0`（取消上限）或 `--branch <分支>`。切换发布模式不会自动转换已有的同名版本。

默认会镜像最新一个已发布 Release，包括 prerelease。若只想跟随最新稳定版，在 `install` 或 `render` 后加 `--stable-only`。

**只备份，不公开发布**：在 `install` 或 `render` 后加 `--keep-draft`。草稿标题以「（仅草稿备份）」结尾，使用有推送权限的账号查看 [GitHub Releases 列表](https://docs.github.com/en/rest/releases/releases#list-releases)。草稿仍存放在 GitHub，仓库写入者可以手动发布它。两种模式遇到对方的同名版本会停止；更新工作流时应保留原模式。若上游不允许复制附件，不要开启附件镜像。

需要限制单个 Release 的附件总量时，可加 `--max-release-bytes <字节数>`；默认 `0` 表示不限制。`install` 默认要求目标目录是 Git 仓库并打印当前分支，纯文件渲染或特殊目录可加 `--skip-git-check`。

只想生成文件内容可以执行：

```powershell
python scripts/fork_autosync.py render --upstream 原作者/原仓库 --branch main
```

### 方式 B：手动复制模板

打开 [sync-upstream.yml 模板](skills/github-fork-autosync/references/sync-upstream.yml)，把它保存到自己仓库的：

```text
.github/workflows/sync-upstream.yml
```

替换模板中的四个占位值，按需调整已有的 `KEEP_DRAFT`：

```yaml
UPSTREAM: <OWNER>/<REPO>       # 改成上游的 原作者/原仓库
DEFAULT_BRANCH: <DEFAULT_BRANCH>  # 一般是 main，也可能是 master
INCLUDE_PRERELEASES: "true"     # false 时只选最新稳定版，跳过 prerelease
MAX_RELEASE_BYTES: 0            # 0 不限制；否则超过附件总量上限就提前失败
KEEP_DRAFT: "false"             # true 时仅存为草稿，不公开发布
```

还要把文件头部的原库地址占位符替换为真实地址：

```yaml
# Upstream-URL: https://github.com/原作者/原仓库
```

使用 `fork_autosync.py render/install` 时该行会自动生成，无需手工修改。

同时把两处 `__VERSION__` 替换为当前 skill 版本（文件头与 `AUTOSYNC_VERSION`）：

```yaml
# github-fork-autosync-version: 2.7.0
AUTOSYNC_VERSION: "2.7.0"
```

不要填自己的用户名作为 `UPSTREAM`，否则会同步自己。文件名必须是 `.yml` 或 `.yaml`；GitHub Actions 只识别默认分支上的工作流配置。

提交文件后，仓库顶部应出现 **Actions**，左侧能看到 **Sync fork with upstream**。

## 第三步：权限和安全边界

模板已经用最小权限声明：

```yaml
permissions:
  contents: write
```

这个权限用于推送源码快照和创建、上传 Release。GitHub 会根据工作流里的 `permissions` 调整 `GITHUB_TOKEN` 权限，所以新仓库通常不需要额外扩大默认权限。若推送仍被拒绝，按日志检查：

- 组织或仓库是否限制 GitHub Actions 提升到 `contents: write`；
- 目标分支是否有分支保护或规则集禁止 `github-actions[bot]` 直接推送；
- 是否出现了 `Refusing to allow a GitHub App to create or update workflow`，这通常说明 workflow 文件发生了改动，而不是普通代码权限不足。

通过本机 `gh` 或 HTTPS 写入 `.github/workflows/` 时，OAuth Token 除 `repo` 外还需要 `workflow` scope。预检可运行 `gh auth status`；缺少时执行 `gh auth refresh -h github.com -s workflow`。使用 GitHub App 或 PAT 时，也要确认具备 Contents 和 Workflows 写权限。

`GITHUB_TOKEN` 是临时令牌，不需要把个人 PAT 或密码写进仓库。

Fork 会保留它创建时已有的上游 workflows。同步只修改非 workflow 源码，旧 CI、发布、签名或公证流程可能继续被事件触发，也可能因为 Fork 缺少密钥而失败。建议在第一次运行前打开 Fork 的 **Actions**，禁用自己不打算使用的上游工作流，只保留 **Sync fork with upstream**。这一步是降低失败邮件和供应链风险，不是代码同步能否成功的前提。

GitHub 还会在部分公共 Fork 上自动禁用整个 Actions，并在页面显示 “Workflows on this fork have been disabled”。此时 REST `actions/permissions` 仍可能返回 `enabled: true`，workflow 也显示 `active`，但 `workflow_dispatch` 会返回 HTTP 422 `Actions has been disabled for this repository`。先禁用无关的继承工作流，再由仓库所有者打开 Fork 的 Actions 页面，点击 “I understand my workflows, go ahead and re-enable them”。这个 Fork 级开关无法通过当前权限 API 清除。

## 第四步：手动运行并看真实日志

打开自己仓库的 **Actions → Sync fork with upstream → Run workflow**。

成功时重点看日志，不要只看绿色对勾：

- `Validate configuration`：占位符和 `UPSTREAM` 格式均正确。
- `Align repo with upstream (keep fork workflows)`：
  - 没有变化时出现 `already up to date with upstream <完整 SHA>`；
  - 有变化时出现 `synced fork snapshot to upstream <完整 SHA>`，并产生一条 `chore(sync): align with upstream <短 SHA>` 提交。
- Release 步骤：
  - 上游没有已发布 Release：`upstream has no published releases, skip mirroring`；
  - 已有完整镜像：`already mirrored and verified: <tag>`；
  - 仅草稿模式成功：`draft mirror verified: <tag>`；
  - 新镜像成功：`published verified mirror release: <tag>` 和 `mirror verified: <tag>`；
  - 失败时任务以红色结束，错误前缀为 `::error::`。

工作流还启用了同一仓库的并发串行：前一次任务若正在上传，后来的任务会等待，避免同时 push 或重复创建 Release。任务超时上限为 120 分钟。

## Release 镜像如何自愈

旧版模板可能留下已发布但少附件或没有来源清单的镜像。默认模式只接管标题严格等于“上游仓库名 + tag +（自动镜像备份）”，或旧版“上游仓库名 + tag +（镜像备份）”的 Release。仅草稿模式只认“上游仓库名 + tag +（仅草稿备份）”且尚未发布的草稿。请勿把这些保留标题用于人工 Release。

规则如下：

- 草稿按文件续传。每批上传及重试前重新检查草稿状态，只传缺失或未通过校验的文件。若草稿已经发布、被替换或出现额外附件，停止上传。单个文件中断后仍需整文件重传。
- 已发布镜像只增补缺失的上游附件，上传时不带 `--clobber`；每次失败后重新读取远端，只重试仍缺失的附件，不会重复提交已经成功的文件。
- `fork-autosync-manifest.json` 是工具生成的来源清单，和上游二进制分开处理。上游只修改标题、发布说明或预发布标记时，只刷新这份清单；清单的上传可以使用 `--clobber`，但绝不会借此覆盖任何上游附件。
- 已发布镜像在附件最终校验通过后会同步上游的 `prerelease` / `make_latest` 状态；manifest 与实际 Release 标记不再出现不一致。
- 已发布镜像中的上游附件若大小、状态或 SHA-256 不一致，默认拒绝覆盖。确认上游确实替换了同 tag 附件后，可手动派发并输入 `confirm_replace_published_assets=REPLACE_PUBLISHED_ASSETS`；只有显式确认时才用 `--clobber` 替换变化/缺失的预期上游附件，额外附件仍拒绝处理。
- 镜像目录中存在上游没有的额外附件：任务报错，不擅自删除你的文件。
- 上传后远端没有返回可核对的 digest：任务不放行草稿发布；已发布镜像允许旧附件缺少 API digest，并在最终验收时回读全部附件计算 SHA-256。
- 网络操作只对幂等步骤做有限次重试；创建草稿命令报错后会按 tag 回查，若服务端其实已经创建则继续核对附件。
- GitHub 创建草稿后可能短暂查不到新 Release：工作流会以 2、4、8 秒递增间隔只读取最近一页 Release（`per_page=100`），最多 6 次，不再分页读取全部历史。GitHub 的按 tag 查询接口不会返回草稿，因此不能用于这一场景。
- 草稿等待过程中遇到临时网络错误或 5xx 不会立即失败，而是继续利用剩余轮询窗口；最终仍失败才结束任务。
- 下载前后会重新读取上游 Release 与附件快照；标签、Release ID、附件 ID、大小、状态或 digest 发生变化时任务失败重跑，避免把两次不同快照拼在一起。
- 下载前检查附件总大小与 runner 可用空间，并额外预留 256 MiB；磁盘不足时在产生大额下载前失败。
- 上游标签以 `-` 开头或包含控制字符时任务直接失败，所有 `gh` 位置参数都放在 `--` 之后，避免被解析成命令行选项。
- 默认只镜像运行当天最新的一个已发布 Release，包括预发布版；若上游一天内连续发布多个版本，中间版本不会自动补录。设置 `INCLUDE_PRERELEASES: "false"` 后，只选择未标记 prerelease 的最新稳定版。

要核对镜像，可打开 Fork 的 Releases，确认标题带“自动镜像备份”，下载 `fork-autosync-manifest.json`，将其中每个附件的 `size` 和 `sha256` 与实际文件比对。上游附件名称与内容不变；清单是额外增加的元数据文件。

## 旧镜像标题迁移

旧版或定制版工作流可能使用 `repo tag (mirror)`、上游标题加“（镜像备份）”等历史标题。运行时不会放宽归属校验，而是提供显式迁移命令：

```powershell
python scripts/fork_autosync.py migrate-release-title `
  --repo supdeme/example `
  --tag v1.2.3
```

命令默认只做 dry-run。它会读取目标 Fork 的 `parent` 作为上游，验证旧标题属于已知镜像格式、Release 说明包含原库地址和镜像来源、上游附件全部存在且名称、大小、可用 digest 一致，并拒绝额外附件、草稿和人工 Release。确认输出无误后加 `--apply` 才会 PATCH 标题；附件、说明和发布状态都不会修改。非 Fork 或 `parent` 丢失时可显式传入 `--upstream owner/repo`。

批量查看一个 Fork 的全部旧 Release：

```powershell
python scripts/fork_autosync.py scan-legacy-titles --repo supdeme/example
```

该命令只读，输出 `current`、`migratable`、`blocked` 及原因；支持 `--json`。

## 每日巡检与批量升级

本仓库的 [Fork 巡检](https://github.com/supdeme/github-fork-autosync/actions/workflows/audit.yml) 计划每天北京时间 **21:13** 运行。点进一次运行的 **Summary**，优先看表格顶部的异常，点击同步结果可打开对应的 Actions 记录。巡检使用只读权限，仅列出仓库所有者的公开 Fork，不会代为升级或发布 Release。

在自己的账号启用时，把 [audit.yml](.github/workflows/audit.yml)、仓库入口和技能目录放在自己拥有的非 Fork 仓库中，启用 Actions。工作流按仓库所有者自动选取账号，不需要个人令牌。只复制技能目录即可在本地用已登录的 `gh` 运行：

```sh
python scripts/fork_autosync.py audit --owner supdeme --public-only
python scripts/fork_autosync.py upgrade --owner supdeme --repos galaxy,sculta
python scripts/fork_autosync.py upgrade --owner supdeme --repos galaxy,sculta --apply
```

- **巡检**：只统计默认分支最近 30 条运行里的定时和手动同步。最近一次已完成的同步失败时，即使有新的同步在跑，也保留失败提示。停用、无记录、超时（默认 48 小时）、查询失败、缺失或非标准工作流等需排查的情况返回 1。仅版本落后、上游已归档或长期无推送只提示。可用 `--stale-hours`、`--quiet-days` 调整阈值。上游活跃度取自 GitHub 的 `pushed_at`，不代表维护承诺。
- **升级**：默认仅预览。先检查 `ready` 列表，再带相同的仓库范围和 `--apply` 执行。需持有更新工作流的权限。只升级当前登录用户的公开 Fork，并且仅接受与已知原版一致的 v2.4.0、v2.5.0、v2.6.0。保留上游、分支、预发布筛选、容量和草稿策略。定制时间或步骤、配置漂移、归档、权限不足、未知版本等会跳过。
- **核验**：只提交 `.github/workflows/sync-upstream.yml`，通过原文件 SHA 防止覆盖并发修改，按提交回读一致才记为 `updated`。查询或写入异常、提交未验证返回 1。升级不主动触发同步，之后可在巡检中核对版本和最近运行。
- 三个命令 `audit`、`upgrade`、`check-updates` 都可用 `--repos a,b` 限定、`--ignore c,d` 排除、`--only-with-workflow` 跳过未安装的 Fork，或用 `--json` 输出明细。不传仓库范围时检查该账号所有可见 Fork。公开分享报告请用 `audit --public-only`。

## 版本和配置检查

每个生成的工作流头部都有 `# github-fork-autosync-version: <版本>`。CLI 版本与工作流版本使用同一常量：

```powershell
python scripts/fork_autosync.py --version
python scripts/fork_autosync.py check-updates --owner supdeme --verify-config
```

`check-updates` 是只读命令，报告 `current`、`outdated`、`newer_than_cli`、`missing`、`legacy`、`config_drift` 或 `query_error`。只要有仓库不属于 `current` 或 `newer_than_cli`，就返回退出码 1。`--only-with-workflow` 忽略未配置同步的 Fork，`--ignore a,b` 可排除仓库，`--json` 适合脚本读取。

`--verify-config` 额外比较 parent、上游地址、默认分支、配置格式和文件头与运行版本。上游资料不可用时返回 `query_error`；已是当前版本或更高版本但配置不一致时返回 `config_drift`。这项检查不代表定时任务实际运行成功，运行结果仍需看 Actions。

只读统计已镜像版本的累计占用：

```powershell
python scripts/fork_autosync.py inventory --repo supdeme/example
```

输出每个自动镜像的附件数量、总字节数、manifest 是否存在及累计空间；`--json` 可供脚本消费。该命令不会删除任何 Release。

手动真实 API 冒烟测试清单见 [docs/live-smoke.md](docs/live-smoke.md)。这些破坏性场景只允许在专用测试仓库执行，不加入自动触发工作流。

## 长期限制

- **只同步一个分支。** 要同步其他分支，可复制 job，分别改 `DEFAULT_BRANCH` 和提交范围；当前模板没有多分支矩阵。
- **不是完整历史归档。** 运行使用 `--depth=1` 取得上游当前树，再在 Fork 里生成同步提交，不会把每个上游 commit 原样拉进提交图。
- **会覆盖本地改动。** 需要定制的代码请放到独立分支或仓库；Fork 的 `.github/workflows/` 会被保留，但上游对 workflow 的更新不会同步过来。
- **旧 Release 不会自动补。** 这是“最新版可下载”方案，不是全部历史版本归档服务。
- **历史镜像默认永久保留。** 每次发现新 Release 会新增镜像，旧镜像不会被自动删除，所以“观察到的版本集合”可能不连续；如果只想保留最近 N 个版本，需要人工或后续独立清理策略。
- **公共仓库长期无活动后定时任务可能暂停。** GitHub 可能停用连续 60 天无活动的公开仓库的定时工作流，包括巡检本身。到 Actions 选中相应工作流，重新启用后再运行并核对结果。
- **Fork 不能直接改成私有。** 需要私有副本时可在导入后转私有，或离开 Fork 网络后继续用脚本同步。
- **Release 重传不等于官方签名。** 仓库会标明自动镜像；涉及法律再分发限制、独立署名或供应链证明的二进制，应额外核对上游许可证与签名策略。
- **不会接管同 tag 的人工 Release。** 若目标仓库已有同名人工草稿或发布，请先改名或清理；格式不符的旧自动镜像先用 `migrate-release-title` 校验迁移。

## 常见问题

**上游默认分支叫 `master` 或别的名字怎么办？**

把模板的 `DEFAULT_BRANCH` 改成真实分支。若 Fork 的默认分支与它不同，确保工作流文件也存在于 Fork 的默认分支，否则 Actions 不会注册该 workflow。

**结果里出现 `already up to date`，但 Release 步骤仍在运行吗？**

会。`exit 0` 只结束源码同步那一个 step，后面的 Release 检查照常执行。

**能同步所有历史 Release 吗？**

当前不能。模板明确选择最新一个已发布 Release；完整多版本归档应另建定时清单、断点续传和额度控制，不能靠把 `--limit` 调大假装完成。

**这会自动把上游 workflow 的修复或安全补丁带过来吗？**

不会。为了避免 `GITHUB_TOKEN` 修改 workflow 的权限限制，Fork 的 `.github/workflows/` 原样保留。你需要自己同步需要的 CI 安全修复。

## 校验与开发

本仓库的测试不访问网络，使用内存模拟的 `gh` 覆盖：

- 工作流参数、特殊分支名的生成和回读、Actions 表达式注入拒绝；
- 使用临时 Git 仓库验证上游文件新增与删除、工作流保留、未跟踪文件排除和重复运行；
- 仅草稿备份、跨模式拒绝接管、完整镜像免下载和预发布标记纠正；
- 安装时不破坏不同内容的已有文件，显式 `--force` 才覆盖；
- 单独复制技能目录后运行、跨版本继承配置、无法识别配置时保留原文件；
- 草稿上传中断、重试前被发布、清单单独更新和错误日志隐藏临时下载链接；
- 内嵌 Python 的语法、并发、超时和工作流配置；
- 附件缺失、大小错误、digest 错误、额外附件与自校验；
- 新 Release 草稿 → 上传 → 校验 → 发布 → 二次运行幂等；
- 模拟上传失败时保持草稿，创建响应丢失时通过 tag 回查恢复；
- 同名人工 Release 拒绝接管、旧版已发布镜像只增量补齐、损坏已发布附件不执行 `--clobber`；
- 上游发布说明变化只刷新生成清单、旧附件没有 API digest 时回读验证、部分上传成功后只重试剩余附件，以及草稿恢复期间被并发发布时拒绝进入覆盖路径；
- 上游附件名在下载前完成路径安全校验，避免恶意名称先落到本地文件系统；
- 上游标签参数注入、自指配置和固定到 commit SHA 的 `actions/checkout` 均有结构或行为测试。
- 默认包含 prerelease 与 `--stable-only` 稳定版选择模式均有行为测试。
- 草稿创建后列表短暂不可见的最终一致性场景有模拟测试，确认等待后继续上传并发布。
- 下载期间上游附件 ID 变化会拒绝运行、磁盘不足会在下载前失败、已发布 Release 的 prerelease 状态会同步。
- 旧标题迁移覆盖已知历史格式、原库来源说明、附件缺失/大小/digest 不一致、额外附件、草稿和人工标题拒绝。
- 版本标记、CLI 版本、Git 仓库预检、MAX_RELEASE_BYTES 上限和草稿轮询瞬时错误恢复均有测试。
- 显式 `REPLACE_PUBLISHED_ASSETS` 修复只覆盖变化/缺失预期附件；manifest 记录 generator_version；check-updates 配置解析和 inventory 输出有测试或真实验证。

执行：

```powershell
python -m unittest discover -s tests -v
```

CI 还会安装固定版本 `actionlint 1.7.12`，同时检查本仓库工作流和脚本渲染后的同步模板。

AI 代理可直接阅读 [skills/github-fork-autosync/SKILL.md](skills/github-fork-autosync/SKILL.md)。

## 授权

本仓库采用根目录 [LICENSE](LICENSE) 中的 **非商业使用许可 1.0**：可学习、复制、修改并继续开源，但禁止商业用途，衍生版本同样受约束。它属于 source-available 许可，不是 OSI 认可的开源许可证。同步别人的仓库时，仍以各上游自己的 LICENSE 为准。

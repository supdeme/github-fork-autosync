---
name: github-fork-autosync
description: 在 GitHub 上把一个别人的仓库完整克隆到自己账号下（优先 fork，失败则 import），配置每天自动与上游同步、把 Release 安装包搬到自己的仓库，做到原作者删库也能独立使用；并统一自己原创仓库的授权策略（源码公开、可改可再开源、禁止商用含衍生）。适用于"帮我把某个 GitHub 仓库复制/克隆/镜像到我的账号并保持更新"和"我开源的仓库要禁止商用"这类请求。
---

# GitHub 仓库克隆/分叉 + 自动同步

目标只有一个：**把上游仓库变成请求者账号下的一等公民仓库，此后自动跟随上游更新，且上游消失后仍可用。**

三条必须同时满足才算完成：仓库存在且归属正确、自动同步工作流已跑通、Release 附件已落到自己仓库。缺一条都不算做完。

## 1. When to fork, when to import / 适用场景与判断

| 情形 | 选择 |
| --- | --- |
| 上游是公开仓库，能点 Fork | **路线 A：Fork**（保留 fork 关系，可与上游双向追溯） |
| Fork 按钮不可用、被禁用，或上游是模板/组织限制 fork | **路线 B：Import** |
| 只想要一次性快照，不需要同步 | 直接 Download ZIP 或 `git clone`，不属于本技能范围 |
| 目标是私有仓库 | 先 Import 或 Fork，再按第 8 节说明处理私有性限制 |
| 需要多个分支长期同步 | 仍走 Fork，但第 5 节的脚本需扩展（默认只同步 main） |

判断口诀：**能 fork 就 fork。** Fork 的唯一代价是拿不到 tag 和 Release，而这个问题无论 fork 还是 import 都要手动补，所以 fork 的代价实际上为零。

## 2. Preflight checks / 前置检查

按顺序确认，任一项不满足先解决再继续：

1. **是否已登录**：浏览器里打开 https://github.com ，右上角出现头像即为已登录；否则先登录（需账号 + 邮箱验证）。
2. **目标仓库是否已存在**：打开 `https://github.com/<自己的用户名>/<仓库名>`，返回 404 才说明还没建过。已存在（200）时不要重 fork，先确认它是不是 fork 自同一上游，否则会得到两个互不相干的副本。
3. **上游是否可访问**：打开上游仓库地址；若 404 说明已被删或转私有，本技能无法执行，需请求者提供其他来源。
4. **本地是否装了 git / gh CLI**（决定走命令行还是纯浏览器）：
   - `git --version` 和 `gh --version` 都成功，且 `gh auth status` 显示已登录 → 走最快路径。
   - 只有浏览器 → 走全 UI 路径，全程不需要本地环境。
5. **gh CLI 最快路径**（已登录时首选）：
   ```
   gh repo fork <上游OWNER>/<上游REPO> --clone=false
   ```
   `--clone=false` 是不落本地盘的关键；不加会把仓库克隆到当前目录。
   Fork 完成后仍需做第 5、6 节，fork 本身不含自动同步和附件。

## 3. Route A: Fork (recommended) / 路线 A：Fork

1. 打开上游仓库页 `https://github.com/<OWNER>/<REPO>`。
2. 页面右上角、Stars 与 Watch 按钮同一行的最右侧是 **Fork** 按钮（按钮上带 fork 数量）。点击。
3. 进入 "Create a new fork" 页：
   - **Owner** 选自己的账号（默认已是自己）。
   - **Repository name** 一般保持不变，除非名字已被占用。
   - 不勾 "Copy the `main` branch only"（要完整历史）。
   - 点绿色 **Create fork**，等待几秒页面跳转。
4. 校验 fork 关系：新仓库页左上角仓库名下方必须出现 **"forked from <OWNER>/<REPO>"**，以及分支状态行 **"This branch is up to date with <OWNER>/<REPO>:main"** 和一个 **Sync fork** 按钮。
   - 有这三样 = 真 fork。
   - 只有仓库、没有 "forked from" = 走成了 import 或普通上传，见第 4 节对比。
5. **Fork 的已知缺失（必须接受并补齐）**：
   - **tag 不会带过来**：分支上的标签页签会显示 "Nothing to show"。
   - **Release 不会带过来**：Releases 页为空。
   - 因此 fork 后 Releases 是空的属于**预期行为**，不是失败。附件补法见第 6 节。
6. 记下 fork 后的地址 `https://github.com/<自己的用户名>/<REPO>`，后续所有设置都在这个仓库上做。

## 4. Route B: Import (fallback) / 路线 B：Import

仅当 Fork 不可用时使用。入口：`https://github.com/new/import`。

1. 打开 `https://github.com/new/import`。
2. **Your old repository's clone URL** 填上游地址 `https://github.com/<OWNER>/<REPO>`（公开仓库免凭据；私有仓库需填带 token 的 URL 或账号密码）。
3. **Repository name** 填目标名，**Privacy** 选 Public。
4. 点 **Begin import**，等待完成（大仓库需要几分钟），完成后点仓库链接进入。

**Import 与 Fork 的实测差别（必须告知请求者，三条损失）：**

1. **不是 fork**：没有 "forked from" 标记，没有 Sync fork 按钮，无法从 GitHub 界面追上上游。
2. **不带仓库描述、话题（topics）、以及 Stars/Watch 之外的元数据**，需要手动补。
3. **不复制 Release 附件文件**：Releases 列表可能带过来了标题，但附件是空的，必须手动重新上传。

Import 的优势：**完整 git 历史 + 携带 tag**，适合需要靠 tag 追溯版本号的场景。代价是自动同步只能完全依赖第 5 节的 Actions 脚本（Fork 至少还有界面按钮保底）。

## 5. Required: configure Actions auto-sync / 必做：配置自动同步

模板文件：`references/sync-upstream.yml`。模板里的 `<OWNER>`、`<REPO>` 必须替换为**上游**的 owner 和仓库名，不要填自己。

放置路径必须是 `.github/workflows/sync-upstream.yml`（三个层级，拼错任何一层 Actions 都不会识别）。

要点说明：

- **cron 用 UTC**：`17 3 * * *` = 每天 03:17 UTC = 北京时间 11:17。写成北京时间会偏移 8 小时。
- **`@v7` 而不是 `@v4`**：`actions/checkout@v4` 依赖 Node 20，已被 GitHub 弃用，运行时会出黄色弃用警告；`@v7` 对应 Node 24。
- **先判祖先再 merge**：脚本先跑 `git merge-base --is-ancestor upstream/main HEAD`，已是最新就 `exit 0`，避免产生空提交把仓库历史搅乱。
- **不使用强推**：真实冲突时 workflow 会失败（红叉），不会覆盖任何内容，需要人工解决。
- 同步只覆盖 `main` 分支；其他分支要复制该 step 并改 `ref` 与远程分支名。

### 5.1 仓库设置（必须先改，否则 push 必失败）

**Settings → Actions → General → 页面底部 Workflow permissions → 选 "Read and write permissions" → Save。**

GitHub 新仓库的默认值是 **Read repository contents permission**（只读）。只读状态下 workflow 能正常启动、能 fetch、能 merge，但最后 `git push origin main` 会被拒（403 / permission denied）。这一步是最常见的"跑得到红叉"原因，且报错信息不直观。

改完刷新 Settings 页面确认单选按钮仍停在 "Read and write permissions"，避免点 Save 时被页面顶部的其他保存动作冲掉。

## 6. Required: migrate Release assets / 必做：把 Release 附件搬到自己的仓库

**硬规则（先记住这条，别自作聪明）：**

- **上游有 Release 附件 → 必须原样搬到自己的仓库**，文件名不改、内容不动，并核对 SHA-256。
- **上游没有 Release → 什么都不要做。** 不要自己用 PyInstaller/electron-builder 之类重新打一个包放上去。用户要的是「原作者的成品能长期下载」，不是「你现造的构建产物」。

判断方法：打开上游 `releases/latest`，看 Assets 数量。`Assets 0` 或 Releases 页显示 "There aren't any releases here" 就是没有。**注意 fork 默认不会继承 tag 和 Release**，所以「fork 里没有」不代表「上游没有」，必须回上游看。

搬的时候一次把 Assets 全搬（平台不同的人都要用），不要只挑自己需要的那个平台。

### 6.1 优先用自动化：让 workflow 自己搬（推荐，已实测）

**不要在本机用 PowerShell/curl 下载上游附件再传上去。** GitHub 的 Release CDN 在国内常常只有几十 KB/s，200 MB 的包要下一个多小时；而 GitHub Actions 的 runner 在 GitHub 自己的网络里，同样的包 **2 分钟**就能完整镜像过去。

`references/sync-upstream.yml` 已内置这一步（`Mirror latest upstream release`），用的就是 runner 上的 `gh`：

- `gh release list --repo <UPSTREAM> --limit 1` 取上游最新 tag；**取不到就直接跳过**，绝不自己打包。
- `gh release view` 检查本地是否已有同 tag，有就 `already mirrored` 跳过，幂等，重复运行安全。
- `gh release create` 建镜像 Release（标题带「镜像备份」），`gh release download` 抓全部附件，`gh release upload --clobber` 上传。
- 上传后 Releases 页会出现 `<REPO> <TAG>（镜像备份）`，附件名与上游完全一致。

实测记录（CrossDesk v1.7.7）：12 个附件共 224 MB，runner 用时 2 分 19 秒完成，所有附件的 SHA-256 与上游页面显示的一致。

只有在「用户要求立刻拿到某一个包、且不想等定时任务」时才走手动路线（第 6 节正文那套）。

Fork 和 Import 都拿不到 Release 的**实际附件文件**，重传是唯一办法。Windows 环境实测流程：

1. 打开上游 Release 页，记录：tag 名、Release 标题、说明要点、资产文件名、页面显示的 SHA-256（若有）。
2. 下载并校验（PowerShell）：
   ```powershell
   Invoke-WebRequest -Uri <asset-url> -OutFile <本地路径> -MaximumRedirection 5
   Get-FileHash -Algorithm SHA256 <本地路径>
   ```
   `-MaximumRedirection 5` 用来跟 GitHub 的 release 重定向；把算出的 hash 与页面上的 sha256 逐位比对，不一致就重新下载。
3. 在自己仓库进入 **Releases → Draft a new release**。
4. **Choose a tag** 填与上游**同名**的 tag（不存在则选 "Create new tag: … on publish"）；**Target** 选 `main`。
5. **Release title** 填标题；说明里写明镜像来源与校验值，例如：
   ```
   镜像自 https://github.com/<OWNER>/<REPO> 的 v1.2.3
   SHA-256: <hash>
   ```
   写清楚来源是后续排障时唯一可靠的线索。
6. 上传附件：点 **"Attach binaries by dropping them here or selecting them"** 区域。
7. 系统文件选择框弹出后，**把完整本地路径直接粘贴进"文件名"输入框并回车**。比在目录树里逐级点选稳定得多，也不会因为文件被浏览器过滤而看不到。
8. 点 **Publish release**，然后回到 Releases 页确认附件出现在 assets 列表里且大小正确。

## 7. Verification checklist / 验证清单

**禁止用 UI 状态或"看起来成功了"下结论，一律用导航结果或运行日志验证。**

1. 仓库存在：直接用地址访问 `https://github.com/<自己的用户名>/<REPO>`，404 即为没建成。
2. 归属正确：页面左上角显示自己的用户名，不是上游 owner。
3. fork 关系（仅 Fork 路线）：出现 "forked from" 与 Sync fork 按钮。
4. 工作流被识别：Actions 页左侧列表出现 "Sync fork with upstream"。
5. 手动触发一次：Actions → 该工作流 → **Run workflow** → 绿色 Run workflow 按钮。首次成功耗时约 10 秒。
6. 看日志而不是看图标：点进 run → 点 job `sync` → 展开 **Merge upstream main** → 必须看到 `Already up to date with upstream.`（首次同步时则应是 fast-forward 成功、无冲突）。
7. 权限验证：日志里 `git push` 一段没有 403；若有 403，回 5.1 改 Workflow permissions 后重跑。
8. 附件验证：Releases 页的 assets 数量与上游一致，`Get-FileHash` 结果与上游页面 SHA-256 一致。

## 8. Common pitfalls / 常见坑

### 8.1 "按钮点不动"的错误判断（高频误判）

用屏幕坐标点击按钮时，Windows 通知弹窗、输入法浮层、悬浮 tooltip 会吞掉点击事件，表现为按钮毫无反应，极易误判为"按钮被禁用"或"页面卡死"。

正确判断方法：

- 用 **UI Automation 读控件属性**，确认 `isEnabled` 与可用 patterns。`isEnabled=true` 且 patterns 含 `Invoke`，就说明按钮是好的，问题在点击投递而不是按钮状态。
- **操作优先用控件调用（Invoke / 元素的默认 action）而不是坐标点击**：不移动鼠标、不抢焦点、不受任何弹窗遮挡影响。
- 只有当控件树为空（自绘 UI、游戏画面、远程桌面画面）时才退回 **坐标点击 + OCR** 验证。
- 装了 DSH 的 computer-use 插件时，优先用 `find` / `invoke` 一类控件级操作，不要先上坐标点击。

### 8.2 Fork 后看起来"仓库是空的"

Fork 后 Releases 为空、标签下拉显示 "Nothing to show"，都是设计如此，不是 fork 失败。判断 fork 成功的唯一依据是 "forked from" 标记与 Sync fork 按钮。

### 8.3 workflow 能跑但 push 失败（403）

99% 是 Workflow permissions 仍为只读。路径固定：Settings → Actions → General → Workflow permissions → Read and write permissions → Save。改完必须手动重跑一次，历史失败不会自动重试。

### 8.4 定时任务 60 天后静默停止

公共仓库连续 **60 天无提交活动**，GitHub 会自动暂停该仓库的定时工作流。表现是到期不跑、没有任何通知。唤醒方式：Actions 页手动 **Run workflow** 一次即可恢复。长期维护建议在上游有更新时自然产生提交，或在第 60 天前后手动跑一次。

### 8.5 定时失败没有提醒

`schedule` 触发失败不会弹窗、不发邮件（除非单独配置通知），红叉只在 Actions 页里。需要可靠提醒就得自己加失败通知步骤或定期人工检查。

### 8.6 冲突处理

上游改了同名文件且自己的 fork 也改过，`git merge --no-edit upstream/main` 冲突，workflow 失败并停在未合并状态。脚本不会强推覆盖，这是安全设计。处理方式：本地 clone → `git fetch upstream && git merge upstream/main` → 解决冲突 → push；或直接放弃本地改动、用上游版本覆盖该文件后重跑。

### 8.7 只能同步一个分支

模板写死 `main`。上游若用 `master` 或有多条发布分支，需同步修改 `ref`、`git fetch upstream <branch>`、`git push origin <branch>` 三处，一条分支一个 job。

### 8.8 Fork 仓库不能设为私有

GitHub 规定 fork 出来的仓库不能转为私有，Settings 里会直接拒绝；唯一出口是 **Leave fork network**（Settings 底部 Danger Zone 附近），但离开 fork 网络后 Sync fork 按钮消失，只能靠第 5 节的脚本同步。要求私有仓库时，直接走 Import，再设为私有。

### 8.9 路径/文件名类低级错误

- 工作流必须放在 `.github/workflows/`，文件名后缀必须是 `.yml` 或 `.yaml`。
- 上传文件时系统文件名输入框粘完整路径最稳，避免目录树过滤导致文件"看不见"。
- 替换占位符时不要把 `<OWNER>/<REPO>` 换成自己的账号，否则会同步到自己。

### 8.10 Fork 页面默认只复制一个分支

`/fork` 页面底部有 `Copy the <branch> branch only` 复选框，**默认是勾上的**。勾着提交等于只复制那一个分支，`main` 可能压根不存在，后面的工作流全部作废。

**先取消勾选，再点 Create fork。** 如果已经勾错了：fork 出来删掉重建，比事后补分支省事。

### 8.11 默认分支不是 main 时，Actions 认不到你的工作流

GitHub 只在**默认分支**上注册 workflow。别人仓库的默认分支可能是 `mcp`、`dev`、`master`，你把 `sync-upstream.yml` 提到 `main` 后打开 Actions 会看到 "This workflow does not exist"。

两种修法：

1. Settings → General → Default branch 改成 `main`（要点确认弹窗，容易点错）。
2. **更快**：把同一份 workflow 文件也提交到默认分支。文件里 `ref: main` 照旧，schedule 从默认分支注册、作业 checkout 的仍是 `main`，属于正常用法。

验证：Actions 左侧 Workflows 列表里出现 `Sync fork with upstream` 才算注册成功。
## 9. Licensing policy / 授权策略（默认非商用）

用户对自己**原创**仓库的默认要求（当次没特别说明就按这个来）：

- **允许**：他人拿去用、拿去改、也可以把改完的版本继续开源 / 再分发。
- **禁止**：任何商业用途——出售、出租、许可、集成或捆绑进付费产品与服务、广告变现、付费下载、按次收费、代客部署收费、在公司内用于营利性经营。
- **衍生同样禁止商用**：改过的版本也受同一约束，不能换个名字就拿去卖。
- **保留声明**：再分发必须带 LICENSE 与版权声明，不得移除或改写。

落地：在仓库根目录放 `LICENSE`（模板见 `references/noncommercial-license.txt`），README 末尾补一段中文说明。**不要**用 MIT / Apache-2.0 / BSD，它们明确允许商用，和需求相反。

必须跟用户讲清的一句话：**「源码公开 + 禁止商用」严格来说不是 OSI 认可的开源许可，而是 source-available。** GitHub 的 About 会显示 `View license`，不是 `MIT license`。别让用户以为自己在用 OSI 开源证。

边界：只对自己原创的仓库套这套策略。**fork 来的别人仓库一律保留上游 LICENSE**，改动上游许可属于侵权。
## 10. Reporting back to the user / 输出给用户的汇报要点

汇报只讲结论与证据，不写过程流水账：

1. **仓库地址**：`https://github.com/<用户名>/<REPO>`（给可直接点的链接）。
2. **走的是哪条路线**：fork 还是 import；若是 import，明确说出三条损失（不是 fork、无 Sync fork、无描述/话题）。
3. **自动同步状态**：cron 表达式换算成当地时间的说明（`17 3 * * *` = 北京 11:17），以及手动触发那次 run 的日志结论（是否出现 `Already up to date with upstream.`）。
4. **权限已改**：确认 Workflow permissions = Read and write，并说明这是必须步骤。
5. **Release 附件**：搬迁了几个、文件名、SHA-256 是否与上游一致；未搬的说明原因。
6. **遗留限制**（务必主动说明，不要让用户以为一劳永逸）：60 天无活动会被暂停、只同步 main、冲突会红叉需人工处理、定时失败无通知、fork 无法转私有。




### 8.12 镜像 tag 会反过来触发上游的 Release 流程（必做前置动作）

`gh release create <tag>` 在 fork 里除了建 Release，**还会推一个同名 tag**。上游仓库如果配了 `on: push: tags:` 的 Release 工作流，这一下就会把它唤醒；fork 里没有签名密钥、发布 token、公证环境，必然失败，而且是**每次镜像都失败一次**。

正确顺序（推 `sync-upstream.yml` 之前就做完）：

1. 打开 fork 的 Actions 侧栏，认清楚哪些是上游自带、哪些是你自己的。
2. **先禁用**这几类上游工作流：`Release`、`Release Dry Run`、`Supply Chain`、`CI`（Rust/C++/Node 全量测试在 fork 里通常跑不动）、以及任何 macOS / 签名 / 公证专用流程。
3. 再推同步工作流、再跑第一次。
4. 只保留 `Sync fork with upstream` 和你确实想当探针的轻量流程（如 `linux-e2e`、`windows capability probe`，它们默认只手动/定时触发）。

禁用不会影响 `merge-upstream`；同步只是合并代码，不依赖任何上游 CI。

### 8.13 禁用工作流只挡未来，不挡正在跑的

点完 `Disable workflow` 之后，**之前已经在排队或运行中的运次会继续跑完**，跑完照样发 `Run failed` 邮件。这很容易被误判成"禁用没生效"。

排查话术：

- 看邮件里的 run id / 时间——如果启动时间早于禁用时间，那就是存量，不用管。
- 看 Actions 页面：`Queued` 状态的幽灵运次不会自己消失，需要在该行的 `…` → `Cancel run` 手动取消，否则它会一直占着黄点。

判断"是否真的修好"的唯一标准：**禁用之后新产生的事件里，不再出现这些工作流**。

### 8.14 Fork 对话框的"只复制默认分支"会弹回来

在 `/<upstream>/fork` 页面取消勾选 `Copy the <branch> branch only` 后，点 `Create fork` 的瞬间它会被重新勾上——实测多次如此，不是错觉。

结论：**别指望靠这个勾选拿到全部分支**。要么接受只复制默认分支（对自动同步完全够用，`merge-upstream` 只合并默认分支），要么创建完再用 `git push` 把需要的分支补上。

### 8.15 上游没有 `.github/workflows` 时，第 8.12 步直接跳过

实测 `Jarvis322/macos-sysdata`：`.github/` 下只有 `ISSUE_TEMPLATE`、`FUNDING.yml`、`PULL_REQUEST_TEMPLATE.md`，**没有任何工作流文件**。打开 `/tree/main/.github/workflows` 会直接 404。

判断顺序：

1. 先看 fork 首页有没有 `Actions` 标签页——没有就说明这个仓库从来没配过 CI，`8.12` 的"逐个禁用"整段不适用。
2. 再看 `.github/workflows` 目录是否存在；404 即确认无工作流。
3. 这种情况下**只装 `sync-upstream.yml` 就够**，别去 `Settings → Actions` 里翻列表浪费时间。

### 8.16 用 API 核对"Release 镜像是否真的成功"，别靠网页

`/releases` 页面在标签页开太多时会白屏，或赶上网络抖动直接 `ERR_CONNECTION_RESET`，很容易误判成"镜像失败"。用一条命令就能拿到权威结果：

```powershell
# 上游最新
curl.exe -s https://api.github.com/repos/<UPSTREAM>/releases/latest |
  ConvertFrom-Json | Select-Object tag_name, @{n='assets';e={($_.assets.name -join ', ')}}
# 自己的 fork
curl.exe -s https://api.github.com/repos/<YOU>/<REPO>/releases |
  ConvertFrom-Json | Select-Object tag_name, @{n='assets';e={($_.assets.name -join ', ')}}
```

验收标准：**两边 `tag_name` 一致、`assets` 文件名与大小逐个相同**。

实测 `macos-sysdata` 镜像结果（可作参照）：

| 端 | tag | 附件 |
|---|---|---|
| 上游 Jarvis322 | v1.13.4 | SysDataMenu-1.13.4.dmg(8.6MB), SysDataMenu-1.13.4.zip(4.2MB), SystemDataUnpacked.dmg(8.6MB) |
| fork supdeme | v1.13.4 | 同上，三个文件名与大小完全一致 |

`gh release download --pattern "*"` 默认下载全部附件，大小天然对齐；只有附件里含子目录或 `.app` 内部结构时才需要额外校验。

### 8.17 上游 Release 的 tag 会自动建到 fork，不需要手动打 tag

`gh release create "$TAG" --repo "$GITHUB_REPOSITORY"` 会在目标仓库**自动创建同名 tag**（指向当前默认分支 HEAD 或 `--target` 指定提交）。所以"同步 tag"在镜像流程里是隐含完成的，不用额外写 `git tag` 或 `gh api` 动作。

### 8.18 上游改许可（relicense）时，fork 保持原样不动

`macos-sysdata` 上游有 `chore: relicense to proprietary` 提交——即项目从开源转向专有许可。这类情况**不要**顺手改成自己的许可证：fork 的价值是"原样镜像"，改许可会让 fork 与原项目法律状态不一致。

正确做法：只记录事实（在交付说明里点明"该 fork 沿用上游专有许可"），不改 `LICENSE` 文件。

### 8.19 Fork 同名冲突：只能加 owner 前缀，改名后 fork 关系不变

同一个账号下不能有两个同名仓库。当两个**不同的上游仓库名字相同**（如 `emilkowalski/skills` 与 `mattpocock/skills` 都叫 `skills`）时，第二个 fork 必须在 `/fork` 页面的 `Repository name` 里改名。

推荐命名：**`<上游owner>-<原名>`**，例如 `emilkowalski-skills`、`mattpocock-skills`。理由：保留原名做后缀便于识别，前缀标明来源，且不会与将来新增的上游冲突。

要点：

1. 改名只影响 URL，**fork 关系保留**（页面仍显示 `forked from <upstream>`），`merge-upstream` 与每日同步不受影响。
2. `sync-upstream.yml` 里的 `UPSTREAM` 变量指向**上游全名**（`owner/repo`），与本仓库名无关，所以改名后无需改工作流。
3. 旧 URL 会 301 跳转到新 URL，但本地 clone 的 `origin` 仍是旧地址；重命名后如要彻底干净，执行 `git remote set-url origin <新地址>`。
4. `/fork` 页面默认把名字填成上游名，一旦与已有仓库冲突，页面会实时提示 `The repository <name> already exists on this account`。**看到这条提示不要点 Create fork**，先改名。

### 8.20 `Run workflow` 二次弹窗的按钮坐标不固定，必须每次数

点 `Run workflow` 后会弹出一个含 `Use workflow from` 下拉的小窗，里面的绿色 `Run workflow` 按钮**纵向位置随内容浮动**（实测同一仓库两次分别落在 y≈410 与 y≈521，相差 110px）。沿用上次坐标会点在按钮外，表现为"弹窗关闭但没生成运次"。

正确做法：

1. 点击 `Run workflow` 后**先截图**；
2. 在截图上确认绿色按钮的实际位置再点；
3. 点击成功的标志：按钮变成加载态（转圈），随后页面顶部出现 `Workflow run was successfully requested.`。

排查口诀：**"点了没反应" 90% 是坐标错，不是 GitHub 故障**。先验证是否有运次生成（刷新列表或看 API），再考虑别的原因。

### 8.21 `git push` 同步会被 `.github/workflows/*` 挡住 —— 改用服务端 merge-upstream

**实测故障**：PowerToys fork 的定时同步失败，日志为

```
! [remote rejected] main -> main
  (refusing to allow a GitHub App to create or update workflow
   `.github/workflows/dependency-review.yml` without `workflows` permission)
error: failed to push some refs to 'https://github.com/<you>/<repo>'
```

原因：`GITHUB_TOKEN` 是安装令牌，**没有 `workflows` 权限**，任何包含 `.github/workflows/` 变更的 push 都会被服务端拒绝。上游越活跃（如 PowerToys 经常改自己的 CI），这个坑越早踩到。

> 注意：`permissions:` 里写 `workflows: write` 是无效的，GITHUB_TOKEN 根本没有这个 scope，不要浪费时间。

**正确做法：用 `merge-upstream` 服务端合并**，它由 GitHub 内部执行，绕开 push 限制：

```yaml
      - name: Merge upstream main (server-side API)
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        run: |
          set -o pipefail
          OUT=$(gh api -X POST "repos/${GITHUB_REPOSITORY}/merge-upstream" -f branch=main 2>&1) && {
            echo "merge-upstream OK:"; echo "$OUT"; exit 0
          }
          echo "merge-upstream 失败输出: $OUT"
          if echo "$OUT" | grep -qi "already up to date"; then
            echo "已是最新，视为成功"; exit 0
          fi
          echo "::error::服务端合并失败"; exit 1
```

要点：

1. **不要**再写 `git remote add upstream / git fetch / git merge / git push` —— 只要上游改过 workflow 文件就必然失败。
2. `merge-upstream` 返回 409/422 时多半是"already up to date"或真冲突，必须先 grep 判断，否则会把正常情况当失败。
3. 该接口**有频率限制**（约每分钟一次），高频手动触发会拿到 429。
4. 若确实必须走 git push（例如要在 fork 里保留自己的 workflow 改动），只能换成带 `workflow` scope 的 PAT 存为 secret，`GITHUB_TOKEN` 无法替代。

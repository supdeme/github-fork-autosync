---
name: github-fork-autosync
description: 在 GitHub 上把一个别人的仓库完整克隆到自己账号下（优先 fork，失败则 import），配置每天自动与上游同步、把 Release 安装包搬到自己的仓库，做到原作者删库也能独立使用；并统一自己原创仓库的授权策略（源码公开、可改可再开源、禁止商用含衍生）。适用于"帮我把某个 GitHub 仓库复制/克隆/镜像到我的账号并保持更新"和"我开源的仓库要禁止商用"这类请求。
---

# GitHub 仓库克隆/分叉 + 自动同步

目标只有一个：**把上游仓库变成请求者账号下的一等公民仓库，此后自动跟随上游更新，且上游消失后仍可用。**

三条必须同时满足才算完成：仓库存在且归属正确、自动同步工作流已跑通、Release 附件已落到自己仓库。缺一条都不算做完。

> **2026-12 起：同步脚本统一为 v2（read-tree 快照对齐）。** 旧的 git push / merge-upstream 两种写法都会被 workflow 权限挡住，见 §8.21；模板见 `references/sync-upstream.yml`。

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
- **快照对齐（v2，见 §8.21）**：`fetch --depth=1` 后 `read-tree -u --reset FETCH_HEAD`，把 `.github/workflows` 换回 fork 原来的，再 `commit` + `push`；无变化时 `git diff --cached --quiet` 直接退出，不产生空提交。
- **不使用强推**：整棵树的提交是快进推送，不需要 force；`git push origin HEAD:main` 即可。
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
5. 手动触发一次（若弹窗报 `Workflow details could not be loaded`，见 §8.24；实在点不动就等下一次定时）：Actions → 该工作流 → **Run workflow** → 绿色 Run workflow 按钮。首次成功耗时约 10 秒。
6. 看日志而不是看图标：点进 run → 点 job `sync` → 展开 **Align repo with upstream (keep fork workflows)** → 必须看到 `already up to date with upstream <sha>` 或 `chore(sync): align with upstream <sha>` 提交成功。
7. 权限验证：日志里 `git push` 一段没有 403/422；若出现 `Refusing to allow a GitHub App to create or update workflow`，说明用的还是旧模板或 `.github/workflows` 没恢复成 fork 版本（见 §8.21）。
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

公共仓库连续 **60 天无提交活动**，GitHub 会自动暂停该仓库的定时工作流。表现是到期不跑、没有任何通知。唤醒方式：Actions 页手动 **Run workflow** 一次即可恢复（若弹窗报 Workflow details could not be loaded，见 §8.24）。长期维护建议在上游有更新时自然产生提交，或在第 60 天前后手动跑一次。

### 8.5 定时失败会发邮件，但邮件里没有原因

实测 GitHub 会在 `schedule` 失败时给仓库所有者/最近修改 workflow 的人发 "Run failed" 邮件（本次 agent-desktop、PowerToys 都收到了），但邮件里**没有失败原因**，还得点进日志看。别依赖它做唯一提醒：重要仓库还是加一个失败通知 job，或自己定期看 Actions 列表。

### 8.6 冲突处理（v2 下不再有合并冲突，但本地改动会被覆盖）

v2 用 `read-tree -u --reset FETCH_HEAD` 把整棵树换成上游快照，**不会产生 merge 冲突**，但代价是：**除 `.github/workflows/` 以外，你在 fork 里手改的任何文件，都会在下次同步时被上游版本覆盖**（上游删了的文件也会被删）。所以：

- 想长期保留的 fork 侧改动，不要直接放 fork 的 main 上；另开分支/本地仓库保存，或提 PR 给上游。
- 需要保留的自定义 workflow 就放在 `.github/workflows/` 下——这个目录会被 v2 原样保留（见 §8.21）。
- 若你用旧模板（git merge）撞上冲突：workflow 会红叉停住，按 git 的冲突流程处理，或干脆换成 v2 让树对齐。

### 8.7 只能同步一个分支

模板写死 `main`。上游若用 `master` 或有多条发布分支，需同步修改 `git fetch --depth=1 upstream <branch>` 与 `git push origin HEAD:<branch>` 两处（v2 没有 `ref:` 字段），一条分支一个 job。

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

### 8.12 镜像 tag 会反过来触发上游的 Release 流程（必做前置动作）

`gh release create <tag>` 在 fork 里除了建 Release，**还会推一个同名 tag**。fork 里通常带着上游的 `on: push: tags:` 工作流副本（fork 复制了 workflow 文件），这个新 tag 会在**你的 fork 里**把它触发；fork 里没有签名密钥、发布 token、公证环境，必然失败，而且是**每次镜像都失败一次**。（是 fork 自己的那份在跑，不是上游仓库被唤醒——但照样会给你发失败邮件。）

正确顺序（推 `sync-upstream.yml` 之前就做完）：

1. 打开 fork 的 Actions 侧栏，认清楚哪些是上游自带、哪些是你自己的。
2. **先禁用**这几类上游工作流：`Release`、`Release Dry Run`、`Supply Chain`、`CI`（Rust/C++/Node 全量测试在 fork 里通常跑不动）、以及任何 macOS / 签名 / 公证专用流程。
3. 再推同步工作流、再跑第一次。
4. 只保留 `Sync fork with upstream` 和你确实想当探针的轻量流程（如 `linux-e2e`、`windows capability probe`，它们默认只手动/定时触发）。

禁用不会影响 v2 同步（只做快照对齐，不依赖任何上游 CI）；反过来，上游 workflow 的新版本也不会被同步进 fork——`.github/workflows` 永远是 fork 自己的，见 §8.21。

### 8.13 禁用工作流只挡未来，不挡正在跑的

点完 `Disable workflow` 之后，**之前已经在排队或运行中的运次会继续跑完**，跑完照样发 `Run failed` 邮件。这很容易被误判成"禁用没生效"。

排查话术：

- 看邮件里的 run id / 时间——如果启动时间早于禁用时间，那就是存量，不用管。
- 看 Actions 页面：`Queued` 状态的幽灵运次不会自己消失，需要在该行的 `…` → `Cancel run` 手动取消，否则它会一直占着黄点。

判断"是否真的修好"的唯一标准：**禁用之后新产生的事件里，不再出现这些工作流**。

### 8.14 Fork 对话框的"只复制默认分支"会弹回来

在 `/<upstream>/fork` 页面取消勾选 `Copy the <branch> branch only` 后，点 `Create fork` 的瞬间它会被重新勾上——实测多次如此，不是错觉。

结论：**别指望靠这个勾选拿到全部分支**。要么接受只复制默认分支（对自动同步够用，v2 也只同步一条分支），要么创建完再手动把需要的分支补上。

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

注意：这样建出来的 tag **指向的是 fork 默认分支当时的 HEAD**，未必等于上游那个 tag 指向的 commit；镜像的是附件文件本身，文件名与内容不变。要严格对齐 tag 指向，需要额外 `gh api .../git/refs` 操作或 `--target <upstream-tag-sha>`（一般用不到）。

### 8.18 上游改许可（relicense）时，fork 保持原样不动

`macos-sysdata` 上游有 `chore: relicense to proprietary` 提交——即项目从开源转向专有许可。这类情况**不要**顺手改成自己的许可证：fork 的价值是"原样镜像"，改许可会让 fork 与原项目法律状态不一致。

正确做法：只记录事实（在交付说明里点明"该 fork 沿用上游专有许可"），不改 `LICENSE` 文件。

### 8.19 Fork 同名冲突：只能加 owner 前缀，改名后 fork 关系不变

同一个账号下不能有两个同名仓库。当两个**不同的上游仓库名字相同**（如 `emilkowalski/skills` 与 `mattpocock/skills` 都叫 `skills`）时，第二个 fork 必须在 `/fork` 页面的 `Repository name` 里改名。

推荐命名：**`<上游owner>-<原名>`**，例如 `emilkowalski-skills`、`mattpocock-skills`。理由：保留原名做后缀便于识别，前缀标明来源，且不会与将来新增的上游冲突。

要点：

1. 改名只影响 URL，**fork 关系保留**（页面仍显示 `forked from <upstream>`），fork 网络与每日同步不受影响。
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

### 8.21 push 和 merge-upstream 都会被 workflow 权限挡住 —— 用 read-tree 快照对齐（v2，已实测）

**实测故障 1（git push）**：PowerToys fork 的定时同步失败，日志为

```
! [remote rejected] main -> main
  (refusing to allow a GitHub App to create or update workflow
   `.github/workflows/dependency-review.yml` without `workflows` permission)
```

**实测故障 2（merge-upstream 也不行）**：把方案换成服务端 `merge-upstream` 之后，只要上游那一次改动碰了 `.github/workflows/*`，同一道权限检查会再次挡住，日志为

```
merge-upstream output: {"message":"Refusing to allow a GitHub App to create or update workflow `.github/workflows/ci.yml` without `workflows` permission","status":"422"}
::error::upstream merge failed
```

也就是说：**能不能同步，取决于上游这次改动有没有碰 workflow 文件，而不是你用 push 还是 merge-upstream**。不要以为换了 API 就一劳永逸——PowerToys、agent-desktop 都先绿过几天，等上游动了 CI 文件又红回来。

> 注意：`permissions:` 里写 `workflows: write` 是无效的，`GITHUB_TOKEN` 根本没有这个 scope，不要浪费时间。

**真正的解法（v2）：快照对齐 + 保留 fork 自己的 `.github/workflows` 目录，再 push。**

思路：工作区/索引直接换成上游快照，然后把 `.github/workflows` 整个目录换回 fork 原来的。这样提交的 diff 里**永远不出现 workflow 文件** → `GITHUB_TOKEN` 可以正常 push，代码与 Release 全量对齐上游。

```yaml
      - name: Checkout fork
        uses: actions/checkout@v7
        with:
          fetch-depth: 0

      - name: Align repo with upstream (keep fork workflows)
        run: |
          set -euo pipefail
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git remote add upstream https://github.com/<OWNER>/<REPO>.git
          git fetch --depth=1 upstream main
          BEFORE=$(git rev-parse HEAD)
          UPSTREAM_SHA=$(git rev-parse FETCH_HEAD)
          git read-tree -u --reset FETCH_HEAD
          rm -rf .github/workflows
          git checkout "$BEFORE" -- .github/workflows 2>/dev/null || true
          git add -A
          if git diff --cached --quiet; then
            echo "already up to date with upstream $UPSTREAM_SHA"
            exit 0
          fi
          git commit -m "chore(sync): align with upstream ${UPSTREAM_SHA:0:7}"
          git push origin HEAD:main
```

要点：

1. **fetch 用 `--depth=1`**，不需要整段历史；`read-tree -u --reset FETCH_HEAD` 会把索引和工作区都换成上游快照（上游已删除的文件也会被删）。
2. `rm -rf .github/workflows` 之后 `git checkout "$BEFORE" -- .github/workflows`：既恢复 fork 自己的 workflow，也把上游新增的 workflow 文件从索引里去掉（后面的 `git add -A` 会把它们记为删除）。最终树里 `.github/workflows` 与 fork 之前**逐字节一致**。
3. `git commit` 的 diff 只包含非 workflow 文件；`git push origin HEAD:main` 是快进推送，不需要 force。
4. 代价：上游的 workflow 配置不会跟过来（fork 保留旧版）。对镜像用途没影响；上游新加的 workflow 不会出现在 fork 里。
5. **对已经分叉很深的 fork 也适用**（agent-desktop 实测 ahead 5 / behind 125，直接对齐成功）；旧法 `git merge` 在这种仓库上还会冲突。
6. 模板见 `references/sync-upstream.yml`（已是 v2）。2026-12 已把 12 个 fork 全部换成这一版（PowerToys、agent-desktop、LiveContainer、apple-music-downloader、crossdesk、Filee、GeZi-downloader、LiquidMorphFree、ui-moments、macos-sysdata、emilkowalski-skills、mattpocock-skills）。另有 `supdeme/clash`（原 Dreamacro/clash 经存档校验的镜像 fork）**未配同步**——上游 2023-09 后已冻结，加了只会空转。

### 8.22 网页编辑器粘贴会破坏缩进 —— 用 Upload files 进目录，或真粘贴

实测在 GitHub 的 CodeMirror 编辑器里，通过自动化键盘 / UIA 注入多行 YAML 时，内容会被编辑器重排：**每行的前导缩进跑到上一行行尾、空行被吞**。看起来像这样：

```
on:  
schedule:
    - cron: "17 3 * * *"   
workflow_dispatch:
permissions:  
contents: write
```

文件在编辑器里看着"有内容"，但 YAML 结构已经坏了（Actions 会报 Invalid workflow file）。检查时**不能只看 UIA 的 `value`**（CM6 的 UIA 文本也可能失真），要看截图。

可靠做法：

1. 本地先把文件命名为 `sync-upstream.yml`（缩进正确、UTF-8 无 BOM）。
2. 打开 `https://github.com/<user>/<repo>/upload/main/.github/workflows` —— **URL 末尾可以带目录路径**，文件会落进该目录，不是仓库根。
3. `Choose your files` → 文件对话框的「文件名」框直接粘贴完整本地路径 → Enter → 页面出现文件名 → `Commit changes`。整条路径不经过编辑器，缩进 100% 保留。
4. 如果已经存在同名文件：上传同名文件会被当成**修改**提交（实测成功）。
5. 另一种方法：桌面级**真粘贴**（先用 PowerShell `Set-Clipboard` 设内容，再发系统热键 Ctrl+V）在编辑页能保留缩进；但截图/UI 工具会把剪贴板换成图片，两步之间要重新设一次。

### 8.23 核对提交别用 contents API 的首次返回

`GET /repos/<o>/<r>/contents/<path>` 在 commit 之后**可能持续约 1 分钟返回旧内容（旧 size/sha）**，让人误以为提交失败。正确姿势：

- 用 `GET /repos/<o>/<r>/commits?per_page=1` 看有没有新提交，或 `GET /commits/<sha>` 看 `files[].patch`；
- 或者读 `raw.githubusercontent.com/<o>/<r>/<branch>/<path>?nocache=<ticks>`；
- 别把「contents API 还是旧的」当成「没提交上」，然后重复提交一坨。

### 8.24 "Workflow details could not be loaded" —— 手动 Run workflow 可能根本发不出去

手动点 **Run workflow** 时弹窗若显示：

```
Workflow details could not be loaded. Try loading the workflow details again.
```

先点 Retry 等按钮变绿；但即使按钮变绿、点下去转圈，也可能**一个 run 都没生成**（API 的 runs 列表里仍是旧记录）。此时本地用 PyYAML 解析 YAML 是有效的（`on` 在 PyYAML 1.1 里被读成 True 属正常），`actions/workflows` 里该 workflow 的 state 也是 active。

结论：**手动触发失败不等于 workflow 坏了**。别反复点；直接等定时（UTC 03:17 = 北京 11:17）跑一次，用 runs API 核对结论。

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
3. **自动同步状态**：cron 表达式换算成当地时间的说明（`17 3 * * *` = 北京 11:17），以及那次 run 的日志结论（v2 看 `already up to date with upstream <sha>` 或 `chore(sync): align with upstream <sha>`）。
4. **权限已改**：确认 Workflow permissions = Read and write，并说明这是必须步骤。
5. **Release 附件**：搬迁了几个、文件名、SHA-256 是否与上游一致；未搬的说明原因。
6. **遗留限制**（务必主动说明，不要让用户以为一劳永逸）：60 天无活动会被暂停、只同步一条分支、fork 里除 `.github/workflows/` 外的本地改动会被上游版本覆盖、上游的 workflow 配置不会同步过来、定时失败只发不带原因的邮件、fork 无法转私有。

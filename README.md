# 把这个仓库变成我自己的，并且以后自动更新

一句话说明：**你要做的是把别人 GitHub 上的一个仓库复制一份到你自己的账号下，让它成为真正属于你的仓库，并且每天自动把原作者的更新合并过来。** 这样即使原作者哪天删库或者把仓库改成私有，你手上那份照样能用、照样能下载安装包。

整个过程都在浏览器里点，不需要会编程，大约 15 分钟。唯一需要动手输入的是两处仓库名替换和一段配置文件的粘贴。

开始之前请准备：一个 GitHub 账号、一个能正常上网的浏览器。全程用网页操作即可，装不装 git 都可以。

---

## 第一步：登录 GitHub

在浏览器地址栏输入 `https://github.com` 并回车。

**你会看到**：页面右上角出现你的头像（圆形），说明已经登录。如果看到的是 "Sign in" 和 "Sign up" 两个按钮，说明没登录。

点右上角 **Sign in**，输入用户名（或邮箱）和密码，点 **Sign in**。

**如果不对怎么办**：

- 忘记密码：点登录框下方的 **Forgot password?**，按邮件里的链接重设。
- 完全没有账号：点 **Sign up** 注册，需要邮箱并能收到验证邮件。
- 提示账号被锁定或需要二次验证：按页面提示完成验证码/验证器确认，这一步无法跳过。

---

## 第二步：打开上游仓库，点 Fork

"上游"就是原作者的那个仓库。在地址栏打开它的地址，形如 `https://github.com/原作者用户名/仓库名`。

页面右上角、Stars（星星）和 Watch（眼睛）按钮的同一行，最右边有一个 **Fork** 按钮，按钮文字旁边带一个数字（表示已经被 fork 过多少次）。点它。

**你会看到**：跳到 "Create a new fork" 页面，有两个输入框：

- **Owner**（所有者）：下拉里选你自己的用户名；
- **Repository name**（仓库名）：默认和原仓库同名，一般不需要改。

下面的 "Copy the `main` branch only" 不要勾。然后点绿色按钮 **Create fork**，等几秒钟。

**如果不对怎么办**：

- 找不到 Fork 按钮：确认你已经登录（第一步），并且这个仓库是公开的。有些仓库属于组织、或被设置了禁止 fork，这种情况下 Fork 按钮是灰色或没有，请改用"备选方案：Import"（见文末 FAQ 前一段）。
- 提示仓库名已被占用：在 Repository name 里改个名字，比如在后面加 `-my`。
- 点 Fork 后一直转圈：刷新页面，先去看看你账号下是不是已经建出来了——点右上角头像 → **Your repositories** 检查。有时候操作其实成功了，只是页面没跳转。

---

## 第三步：在你的仓库里确认这是"真 fork"

点右上角头像 → **Your repositories**，找到刚才那个仓库点进去。它的地址现在应该是 `https://github.com/你的用户名/仓库名`。

**你会看到**（这三样同时出现才算成功）：

1. 页面左上角仓库名下面，有一行小字 **forked from 原作者用户名/仓库名**；
2. 文件列表上方有一行 **This branch is up to date with 原作者用户名/仓库名:main**；
3. 这行右边有一个 **Sync fork** 按钮。

**为什么这一步重要**：`forked from` 标记和 `Sync fork` 按钮是"真 fork"的唯一证据。如果仓库里没有这两样，说明你拿到的是一个普通副本（或者别人上传的），以后没法通过页面按钮跟上游同步。

**如果不对怎么办**：

- 显示 **This branch is 3 commits behind** 之类：这只是还没追上最新，不影响，后面第四步的自动任务会处理，也可以直接点一下 **Sync fork** → **Update branch**。
- 完全没有 `forked from`：说明第二步实际走成了 import 或者复制，请按下面的"备选方案"重新来一遍，或者继续做第四步——自动同步脚本不依赖 fork 关系，照样能跑，只是少了页面上的 Sync fork 按钮做保底。

**备选方案：Fork 不可用时用 Import**
打开 `https://github.com/new/import`，第一个输入框 "Your old repository's clone URL" 填上游地址 `https://github.com/原作者用户名/仓库名`，下面填仓库名、Privacy 选 Public，点 **Begin import**，等它完成。这条路会带上完整的提交历史和版本标签，但**不是 fork**：没有 `forked from`、没有 Sync fork 按钮、不带仓库描述和话题，也不复制 Release 里的安装包文件。

---

## 第四步：给它加上每天自动同步

你要在**自己的仓库**里新建一个配置文件。GitHub 会自动读取它并每天执行一次同步。

1. 在你自己的仓库页面，点文件列表右上方的 **Add file** 按钮，选 **Create new file**。
2. 在文件名输入框里，**一字不差**地输入：
   ```
   .github/workflows/sync-upstream.yml
   ```
   注意斜杠要自己敲，这是三层目录，打错了不会生效。
3. 在下方的大编辑区里粘贴下面整段内容（从 `name:` 开始到最后一行）：

```yaml
name: Sync fork with upstream
on:
  schedule:
    - cron: "17 3 * * *"
  workflow_dispatch:
permissions:
  contents: write
jobs:
  sync:
    runs-on: ubuntu-latest
    steps:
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


4. **粘贴后必须改两处**，都在倒数第 11 行那一句里：

   ```
   git remote add upstream https://github.com/<OWNER>/<REPO>.git || true
   ```

   - 把 `<OWNER>` 换成**原作者的**用户名；
   - 把 `<REPO>` 换成**原仓库的**仓库名。
   - 注意：填的是**上游（原作者）**的，不是你的。填成自己的会导致"同步自己"，等于没同步。
   - 尖括号 `<` `>` 也要一起删掉，别留着。

   例如上游是 `https://github.com/torvalds/linux`，这一行就变成：
   ```
   git remote add upstream https://github.com/torvalds/linux.git || true
   ```

5. 点页面右上方的绿色按钮 **Commit changes...**，在弹出的对话框里再点 **Commit changes**。

**你会看到**：仓库里多出一个 `.github` 文件夹；页面顶部标签栏多出 **Actions** 标签，点进去左侧能看到名字是 **Sync fork with upstream** 的工作流。

**如果不对怎么办**：

- Actions 里没有这个工作流：检查文件路径是不是 `.github/workflows/sync-upstream.yml`，后缀是不是 `.yml`。
- Actions 报 "Invalid workflow file"：粘贴时缩进被破坏了（YAML 靠空格对齐，不能用 Tab）。网页编辑器粘贴多行 YAML 时可能把缩进挤到上一行行尾，推荐直接在本地写好 `sync-upstream.yml`，打开 `https://github.com/<你>/<仓库>/upload/main/.github/workflows`（URL 末尾带目录）用 **Choose your files** 上传——这条路不经过编辑器，缩进不会坏。
- 编辑区提示不能直接创建：同上，改用 **Upload files**。
- 这个同步脚本已改成"快照对齐"版（2026-12 起）：用上游整棵树覆盖，但保留你自己的 `.github/workflows` 目录，所以上游改 CI 文件时也不会再被权限挡住。细节见 SKILL.md §8.21。

**关于执行时间**：`17 3 * * *` 是 UTC 时间每天 03:17，等于**北京时间每天 11:17**。想换时间就改这两个数字，注意 GitHub 用 UTC，不是本地时间。

---

## 第五步：改 Workflow permissions（这一步最容易漏，漏了必失败）

**不改成"可写"，上面那个自动任务会启动、会运行、看起来一切正常，但最后把更新写回你仓库的那一步会失败（报 403 / permission denied）。这是最常见的失败原因。**

操作路径（全部在你自己的仓库里）：

1. 点仓库页面顶部的 **Settings** 标签；如果看不到，说明你不是这个仓库的管理员（自己的仓库一定有）。
2. 左侧栏找到 **Actions**，点开，再点其中的 **General**。
3. 把页面**滚动到最底部**，找到 **Workflow permissions** 一节。
4. 选中 **Read and write permissions**（默认选中的是上面那个 "Read repository contents and packages permissions"，只读）。
5. 点这一节旁边的 **Save** 按钮。

**你会看到**：单选按钮停在 "Read and write permissions" 上，页面出现保存成功的提示。刷新一下这个页面，确认它仍然是选中的——如果跳回去了，说明没保存上，重做第 4、5 步。

**如果不对怎么办**：

- 找不到 Workflow permissions：确认路径是 Settings → Actions → General，并且确实滚到页面最底部，它在很靠下的位置。
- 保存后刷新又变回只读：检查浏览器是否装了拦截脚本的插件，换一个无痕窗口重试。

---

## 第六步：手动跑一次，用日志验证（不要靠页面状态猜）

1. 点仓库顶部的 **Actions** 标签。
2. 左侧列表点 **Sync fork with upstream**。
3. 右侧有一个 **Run workflow** 下拉按钮，点它，在弹出的小面板里再点绿色的 **Run workflow**。
4. 等约 10 秒，刷新页面。

**你会看到**：列表里出现一条运行记录，前面是**绿色对勾**。点进去 → 点左侧的 job 名 `sync` → 展开 **Merge upstream main** 那一段，日志里应该有一行：

```
Already up to date with upstream.
```

**这才是真正的成功证据。** 绿色对勾只说明任务跑完了，日志里这句话才说明它确认过"已经和上游一致"。第一次同步如果上游有新提交，这里会显示合并成功而不是这句话，同样算通过。

**如果不对怎么办**：

- 红叉（失败）：点进失败的 run，展开红色那一步看日志。
  - 出现 `403` 或 `permission denied` / `remote: Permission to ... denied`：**回到第五步**，Workflow permissions 没改成 "Read and write permissions"。改完必须回来重新跑一次，GitHub 不会自动重试失败的定时任务。
  - 出现 `CONFLICT` / `Automatic merge failed`：你和上游都改过同一个文件的同一处，需要手动解决（见 FAQ"报冲突怎么办"）。
- 找不到 Run workflow 按钮：该工作流只有定时触发时才没有手动按钮，本模板里带了 `workflow_dispatch:`，一定有。没有的话检查粘贴内容是否完整。
- 一周后才发现它从没跑过：见 FAQ"60 天后不动了"。

---

## 第七步（可选但建议做）：把 Release 安装包搬过来

**为什么要做**：Fork 和 Import 都**不会**把 Release 里的实际附件（安装包、压缩包）复制过来，只会留下空的 Releases 页面或只有标题。如果原作者删库，安装包就没了。这一步保证你手上有一份完整的、可下载的副本。

1. 打开上游仓库的 **Releases** 页（仓库右侧栏有 Releases，或地址 `https://github.com/原作者用户名/仓库名/releases`），记下安装包的文件名和页面显示的 SHA-256（如果有）。
2. 在自己电脑上打开 PowerShell，下载并计算校验值：
   ```powershell
   Invoke-WebRequest -Uri "<安装包的下载地址>" -OutFile "C:\Downloads\<文件名>"
   Get-FileHash -Algorithm SHA256 "C:\Downloads\<文件名>"
   ```
   把算出来的 hash 和页面上的 SHA-256 逐位比对，一样才说明下载没坏。不一样就删掉重下。
3. 回到**你自己的仓库**，点右侧栏的 **Releases** → **Draft a new release**。
4. **Choose a tag** 里输入和上游**一模一样**的版本号（比如 `v1.2.3`），下拉里会出现 "Create new tag: v1.2.3 on publish"，选它；Target 保持 `main`。
5. **Release title** 填标题。说明文字里写上来源和校验值，例如：
   ```
   镜像自 https://github.com/原作者用户名/仓库名 的 v1.2.3
   SHA-256: 这里填刚才算出来的值
   ```
6. 找到页面下方的 **Attach binaries by dropping them here or selecting them** 区域，点它，弹出系统的文件选择框。
7. 在弹出的文件选择框里，**把完整文件路径直接粘贴到"文件名"输入框**（比如 `C:\Downloads\app-v1.2.3.zip`），然后回车。这比在目录里一层层点进去稳得多。
8. 点 **Publish release**。

**你会看到**：Releases 页面出现这个版本，附件在 assets 列表里，大小正确。

**如果不对怎么办**：附件传不上去多半是文件太大（单个文件上限 2GB）或者网络中断，重传即可；文件名带特殊字符时先改成本地简单文件名再上传。

---

## 常见问题 FAQ

**问：Fork 按钮点了完全没反应，是不是按钮坏了？**
多半不是。Windows 的通知弹窗、输入法候选框、鼠标悬停提示都可能盖在按钮上方，把这一次点击吃掉，看起来就像"按钮是灰的"。先试着把鼠标移开、点一下页面空白处、关掉右下角弹出的通知，再点一次；或者直接刷新页面重来。另外注意：如果你是通过自动化工具在操作浏览器，判断按钮能不能点应该看控件自身的可用状态（是否 enabled、有没有 Invoke 动作），而不是靠坐标点击的结果——坐标点击被遮挡吞掉是常态，控件调用则不受影响。

**问：workflow 报 403 或者 push failed？**
去 **Settings → Actions → General → Workflow permissions**，选 **Read and write permissions** 并 **Save**，然后回到 Actions 页手动 **Run workflow** 重跑。这是唯一原因，改完就好。

**问：跑了一个月，突然不动了？**
GitHub 对公共仓库有一条规则：**连续 60 天没有任何提交活动，会自动暂停这个仓库的定时工作流**，而且不会有任何通知。恢复方法：Actions 页手动 **Run workflow** 一次即可唤醒。想避免，就在第 60 天前随便手动跑一次，或者别让它长期完全没有提交。

**问：我要的是私有仓库，怎么办？**
Fork 出来的仓库**不能**直接改成私有，GitHub 会拒绝；唯一出口是离开 fork 网络（Settings 页面底部的危险操作区，Leave fork network），但离开后 Sync fork 按钮就没了，只能靠第四步的脚本同步。更省事的做法是：一开始就走 `https://github.com/new/import` 导入，然后再在 **Settings → General → 最底部 Danger Zone → Change visibility → Change to private** 改成私有。

**问：同步会不会把我自己改的东西覆盖掉？**
不会强推。脚本用的是普通 merge：能自动合并就合并；发生冲突就整个任务失败、显示红叉，你的内容原样保留。处理办法：本地 clone 下来 `git fetch upstream && git merge upstream/main` 手动解决冲突再 push，或者干脆放弃本地那处改动、让它跟随上游。

**问：怎么把这个仓库删掉？**
进入仓库的 **Settings**，**滚到页面最底部**找到 **Danger Zone**，点 **Delete this repository**。弹窗里要求你输入**完整仓库名** `你的用户名/仓库名` 来确认，输错不能删。可能还会要求二次验证（密码或验证码）。删除后不可恢复，Release 附件和 Actions 历史一起消失。

---

## 做完之后你就有了什么

- [ ] 一个**完全属于你**的仓库：`https://github.com/你的用户名/仓库名`，原作者删库、改私有都不影响它。
- [ ] 一个**真 fork 关系**（或至少是一个独立副本），页面上能看到 `forked from` 和 **Sync fork** 按钮。
- [ ] 一个**每天自动运行**的同步任务：UTC 03:17 触发，北京时间每天 11:17，自动把上游 `main` 的最新提交合并进你的仓库。
- [ ] 一个**可以随时手动触发**的按钮：Actions → Sync fork with upstream → Run workflow，不用等定时。
- [ ] **正确的写权限配置**：Workflow permissions 已设为 Read and write，同步结果能真正推回你的仓库。
- [ ] （做了第七步的话）一份**带 SHA-256 校验值的 Release 附件副本**，安装包从此不再依赖原作者。
- [ ] 一条**明确的验证记录**：Actions 日志里出现过 `Already up to date with upstream.`，而不是靠页面看起来对不对来判断。

需要留意的几条长期限制：只同步 `main` 一个分支；定时任务失败没有通知，需要偶尔看一眼 Actions 页；60 天无提交会被暂停；冲突时需要人工处理；fork 出来的仓库不能转私有。

---

## 授权策略：可改可再开源，但禁止商用

这套策略针对**自己原创的仓库**（fork 别人的仓库不改上游许可）。

- **可以**：使用、复制、修改，把改过的版本继续开源出去。
- **不可以**：任何商业用途——出售、出租、许可、塞进付费产品或服务、广告变现、付费下载、按次收费、代客部署收费、公司内部营利性使用。
- **改了也不行**：衍生版本同样不能商用，换个名字拿去卖一样违规。
- **保留声明**：再分发要带上 LICENSE 和版权声明。

一个必须说清楚的点：**「源码公开 + 禁止商用」在法律上不是 OSI 认可的开源许可证，叫 source-available 更准确。** GitHub 仓库 About 区会显示 `View license` 而不是 `MIT license`。这不影响别人学习和修改，但如果你要的是「随便用」，那就得换成 MIT；如果你要的是「不许拿去赚钱」，就是现在这套。

落地的做法：仓库根目录放一份 `LICENSE`（本仓库 `skills/github-fork-autosync/references/noncommercial-license.txt` 里有现成模板），README 末尾补一段中文说明，让下载的人一眼看见。

对 fork 来的仓库：**保留上游 LICENSE 不动**。改别人的许可证不是「自定义授权」，是侵权。

---

## Release（安装包）搬运的硬规则

- **原仓库有 Release 附件 → 必须全搬**，文件名不改、内容不动，搬完核对 SHA-256。
- **原仓库没有 Release → 不要自己打包。** 不要用 PyInstaller / electron-builder 之类重新构建一个放上去。用户要的是「原作者的成品能长期下载」，不是你自己造的构建产物。
- fork 默认不继承 tag 和 Release，所以「fork 里没有」不代表「上游没有」，判断必须回上游 `releases/latest` 看 Assets 数量。
判断口径：上游 `releases/latest` 页面 Assets 数为 0，或 Releases 页显示 "There aren't any releases here"。

注意：GitHub 的 Release CDN 在国内网络可能只有几十 KB/s，200 MB 级的包要预留时间，别当它是秒下。

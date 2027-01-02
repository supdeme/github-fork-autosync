# 变更记录

## v2.7.0

- 新增 `audit` 和每天北京时间 21:13 的公开 Fork 只读巡检，集中展示同步结果、最近成功记录、配置、版本与上游状态。
- 新增 `upgrade` 批量预览和显式 `--apply`。仅升级识别出的标准模板，保留每个 Fork 的设置，写入时核对原文件 SHA 并按提交验证内容。
- 巡检、版本检查和升级均可通过 `--repos` 指定范围。新增离线测试覆盖筛选、状态判断、定制模板、并发冲突和回读失败。

## v2.6.0

- 独立安装技能目录即可运行 CLI；仓库根目录的原命令保留为入口。附带同一份非商业许可。
- `install --force` 和 `render --output` 更新已有工作流时继承未指定的分支、预发布筛选、容量上限和草稿模式。新增 `--publish` 和 `--include-prereleases` 以明确切换策略。
- `check-updates --verify-config` 检查文件头与实际运行版本；无法读取上游信息时报告查询失败，避免将其误判为通过或配置错误。
- 草稿每批上传和重试前核对目标状态与已上传文件。仅清单变化且原始附件摘要匹配时，无需重新下载或上传安装包。
- 未传完的上游附件暂不镜像。工作流隐藏 gh 错误信息中的临时 URL。

## v2.5.0

- 在 Git 索引内组装快照，明确保留 Fork 的工作流目录并校验，避免误提交运行器文件。使用完整分支引用，不抓取标签。
- 双方附件及清单的大小、状态、SHA-256 全部吻合时跳过下载；缺少摘要仍走原校验流程。仅目标预发布标记有误时也会纠正。
- 新增 `render/install --keep-draft`：完成校验后保留未发布草稿，两种模式不会相互接管。支持 `inventory` 统计和 `check-updates --verify-config` 检查。
- 修复登录账号能看到上游草稿时的版本选择，以及配置检查时含 `#` 或引号的分支名被截断的问题。

## v2.4.0

- workflow_dispatch 新增 `confirm_replace_published_assets`：默认仍拒绝覆盖已发布上游附件；仅输入精确确认串 `REPLACE_PUBLISHED_ASSETS` 后，才用 `--clobber` 替换变化或缺失的预期附件，额外附件仍拒绝。
- manifest 改为 `generator: github-fork-autosync` 并新增 `generator_version`，与工作流头和 CLI 版本统一；保持内容确定性，不加入运行时间戳。
- `check-updates` 区分 missing、legacy、query_error、config_drift；新增 `--only-with-workflow`、`--ignore`、`--verify-config`，临时 API 错误不再误报为缺失。
- 新增只读 `inventory --repo`，统计自动镜像 Release 数量、附件数、声明大小、manifest 状态及累计占用，支持 JSON，不删除对象。
- 新增 `docs/live-smoke.md`，固定真实 GitHub API 测试清单与清理边界，不把破坏性测试放入自动触发链。
- version 环境变量注入工作流，渲染同时校验 `__VERSION__` 全部替换。
- 测试扩充到 47 项，新增显式发布附件替换、manifest generator_version 和配置解析断言。

## v2.3.0

- 工作流头部写入 `github-fork-autosync-version`，CLI 新增 `--version` 与 `check-updates --owner`，统一版本常量并检测缺失/旧版 Fork。
- 新增只读 `scan-legacy-titles --repo`，批量列出 current / migratable / blocked 旧 Release 标题与原因，支持 JSON。
- 草稿等待期间的临时网络错误和 5xx 不再立即终止，会继续使用剩余轮询窗口；最终失败才抛出最后一次错误。
- prerelease / make_latest 同步直接校验 GitHub PATCH 响应，不再立即依赖最终一致性的列表读取。
- 新增 `MAX_RELEASE_BYTES` 配置与 `--max-release-bytes` 参数，0 表示不限；超过上限时在下载前失败。
- `install` 默认确认目标目录是 Git 仓库并打印当前分支；纯文件目录可加 `--skip-git-check`。
- 文档明确历史镜像默认永久保留、不会自动删除，观察到的版本集合可能不连续。
- 手动模板说明补充第四个 env 配置和版本占位符。
- 测试扩充到 46 项，新增版本标记、CLI 版本、Git 仓库预检、容量上限和轮询瞬时错误恢复。

## v2.2.0

- 预检与排错手册补充：本机 `gh` 必须有 `workflow` scope；公共 Fork 可能被 GitHub 以独立开关禁用整个 Actions，即使 permissions API 仍返回 enabled，网页需要仓库所有者显式重新启用。
- 新增 `fork_autosync.py migrate-release-title`：默认 dry-run，验证已知旧标题、原库来源说明、上游附件名称/大小/digest 后，显式 `--apply` 才迁移到标准标题。
- 已发布镜像在最终校验通过后同步上游 `prerelease` 与 `make_latest` 状态；manifest 和 GitHub Release 标记不再不一致。
- 下载上游附件前后重新读取 Release 与附件快照，比较 Release ID、tag、附件 ID、大小、状态和 digest，发现并发变化立即放弃本次运行。
- 草稿可见性等待改为只读取最近一页 `releases?per_page=100`，不分页全部历史；GitHub 的 `/releases/tags/{tag}` 不返回草稿，不能用于该等待场景。
- 下载前校验附件总大小并预留 256 MiB runner 空间，容量不足时提前失败。
- 手动模板说明明确要求替换 `# Upstream-URL: __UPSTREAM_URL__`。
- 测试扩充到 40 项，新增旧标题迁移安全校验与 dry-run/apply 门禁、下载期间上游变更、已发布 prerelease 状态同步和磁盘容量预检。

## v2.1.4

- 创建草稿后增加 Release 列表最终一致性等待：以 2、4、8 秒递增间隔最多回查 6 次，避免 GitHub 已创建草稿但列表 API 短暂不可见时误报失败。
- 相同等待逻辑也用于“创建命令报错但服务端可能已成功”的恢复路径，覆盖响应丢失与列表延迟叠加的场景。
- 真实端到端运行暴露了该竞态并验证修复目标；测试扩充到 32 项，新增列表延迟可见测试。

## v2.1.3

- 新增 `INCLUDE_PRERELEASES` 配置和 `install/render --stable-only` 选项：默认仍包含 prerelease，显式关闭后只选择最新的非预发布 Release。
- 渲染后的同步工作流头部写入完整 `# Upstream-URL: https://github.com/<owner>/<repo>`；连同 `UPSTREAM` 配置一起保存在会被永久保留的 workflow 目录中，降低 Fork 关系丢失后找不到原库的风险。
- 工作流启动校验新增 prerelease 策略布尔值检查，脚本渲染和手动安装文档同步更新。
- 测试扩充到 31 项，新增稳定版筛选和 `Upstream-URL` 渲染断言。

## v2.1.2

- 把生成来源清单与上游附件分开处理：上游只修改标题、发布说明或预发布标记时，允许仅刷新 `fork-autosync-manifest.json`，不再把已发布镜像误判为损坏。
- 已发布镜像的增量上传改为失败后回读远端，只重试仍然缺失的附件；覆盖响应丢失、批次部分成功和重复文件拒绝场景，不再需要等下一次工作流运行才能恢复。
- 已发布镜像允许旧附件缺少 API digest，改由最终下载回读计算 SHA-256；草稿仍然必须通过 API digest 校验后才能发布。
- 创建草稿的恢复回查若发现目标已经被并发发布，立即停止覆盖路径并要求重跑，避免对已发布 Release 使用 `--clobber`。
- 上游附件名在下载前完成路径安全和重复校验，下载后再核对本地文件集合与 API 列表一致。
- 自动镜像标题校验收紧为“上游仓库名 + tag + 标记”的精确匹配，保留对旧版“（镜像备份）”标题的兼容。
- 测试扩充到 29 项，新增发布说明变更、无 API digest 修复、增量上传部分成功、并发发布恢复和下载前恶意附件名校验。

## v2.1.1

- 拒绝以 `-` 开头或含控制字符的上游 Release 标签；所有 `gh` 位置参数移到 `--` 之后，封堵标签参数注入。
- 接管同 tag Release 前强制校验自动镜像标题标记，人工草稿或发布不再可能被覆盖或代为发布。
- 已发布镜像改为无损增量修复：只上传缺失附件且不使用 `--clobber`；大小、状态或哈希不一致时交人工处理。
- 分支校验按 Git 引用规则收紧，拒绝 Actions 表达式标记并对 YAML 配置做安全引用；工作流运行时拒绝上游指向当前 Fork 自身。
- 创建草稿命令报错后按 tag 回查，覆盖服务端已创建但响应丢失的恢复场景。
- 上传后先释放上游暂存目录，避免最终回读时长期占用约两倍附件空间；附件名增加路径穿越校验。
- `actions/checkout` 固定到 v7.0.1 的完整 commit SHA；CI 增加 actionlint 1.7.12 的实际安装与校验步骤。
- 测试扩充到 24 项，新增标签注入、分支表达式注入、人工 Release 保护、旧镜像增量修复、损坏已发布附件保护与草稿创建超时恢复。
- 更正文件名说明：GitHub 会把空格规范化为点，镜像直接采用 API 返回的规范化名称。

## v2.1.0

- Release 镜像改为“下载校验 → 草稿上传 → 远端核对 → 发布 → 再核对”，失败时保留可恢复草稿。
- 新增 `fork-autosync-manifest.json`，记录来源 Release、附件大小与 SHA-256。
- 新镜像完整接管 Release 附件，支持 GitHub 返回的规范化附件名、分批上传、幂等重试和旧版不完整镜像修复。
- 源码 checkout 改为 `fetch-depth: 1`；提交正文记录上游仓库与完整 commit SHA。
- 增加并发串行、120 分钟超时、配置预检和网络操作有限重试。
- 新增 `scripts/fork_autosync.py`，用于渲染或安装工作流。
- 重写 README 与 `SKILL.md`，拆出排错手册，移除旧 merge 流程和不准确权限说明。
- 新增 17 项离线测试和 GitHub Actions 校验工作流；两个工作流均通过 actionlint 1.7.12。

## v2.0.0

- 源码同步改为 `read-tree` 快照对齐，保留 Fork 自己的 `.github/workflows/`。

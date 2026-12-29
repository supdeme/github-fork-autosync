# 真实 GitHub API 冒烟测试清单

这些场景会创建、修改和删除 Release，只能在专用的公开测试仓库和一次性 fixture upstream 中执行。不要把测试 Release 建在真实备份 Fork 或正式上游中，也不要让本清单随定时任务自动运行。

测试前确认：

- 测试仓库和 fixture upstream 都由测试账号控制，且允许删除 Release。
- `gh auth status` 包含 `repo` 与 `workflow` scope。
- Fork 的 Actions 中只启用 `Sync fork with upstream`，没有无关继承工作流。
- 记录测试仓库已有 Release；测试只清理带测试专用 tag 前缀的对象。

## 必须覆盖

1. **新镜像**：在 fixture upstream 发布带 2–3 个小文件的 `vX.Y.Z` Release，手动运行同步；确认先草稿、上传、发布，目标附件数量为上游附件加 manifest，标题为 `repo tag（自动镜像备份）`。
2. **幂等**：立即重跑；确认不重新上传、不产生新提交或 Release，并输出 `already mirrored and verified`。
3. **说明变化**：只修改上游 Release 标题/说明/预发布标志；确认仅刷新 manifest 和必要的 prerelease/make_latest，不覆盖上游二进制附件。
4. **同 tag 替换附件**：上游在同一 tag 替换一个附件并新增一个附件；第一次运行应失败且目标保持旧内容。输入错误确认字符串仍失败；输入精确的 `REPLACE_PUBLISHED_ASSETS` 后只替换变化/缺失附件，未变化附件不重写。
5. **额外附件保护**：在目标镜像添加一个上游不存在的测试附件；确认普通运行和显式替换都拒绝，不会静默删除。
6. **草稿恢复与最终一致性**：人为保留一个空草稿并重跑；确认按最近一页轮询后继续上传。若测试环境能稳定注入 502，再验证瞬时查询错误不会立即终止。
7. **标题迁移**：在测试仓库创建带已知旧后缀、来源说明和完整附件的旧镜像；确认 `scan-legacy-titles` 标为 migratable，`migrate-release-title` 默认只 dry-run，`--apply` 才改标题。
8. **版本巡检**：确认 `--version`、工作流头版本和 `check-updates --verify-config` 对 current、旧版、缺失、错误配置和查询失败给出不同状态。
9. **容量保护**：临时设置很小的 `MAX_RELEASE_BYTES`，确认在下载附件前失败；恢复配置后运行成功。

## 清理

- 只删除本次创建的测试 tag、Release、draft、临时提交和专用分支。
- 确认测试 Fork 的 Actions 只留下同步任务。
- 将测试结果、运行 URL 和发现的差异记录到 Issue/CHANGELOG；不要只凭绿色图标判定成功，需核对 API 中的附件名称、大小、digest、draft/prerelease 状态与 manifest。

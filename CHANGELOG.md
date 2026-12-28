# 变更记录

## v2.1.0

- Release 镜像改为“下载校验 → 草稿上传 → 远端核对 → 发布 → 再核对”，失败时保留可恢复草稿。
- 新增 `fork-autosync-manifest.json`，记录来源 Release、附件大小与 SHA-256。
- 新镜像完整接管 Release 附件，支持空格文件名、分批上传、幂等重试和旧版不完整镜像修复。
- 源码 checkout 改为 `fetch-depth: 1`；提交正文记录上游仓库与完整 commit SHA。
- 增加并发串行、120 分钟超时、配置预检和网络操作有限重试。
- 新增 `scripts/fork_autosync.py`，用于渲染或安装工作流。
- 重写 README 与 `SKILL.md`，拆出排错手册，移除旧 merge 流程和不准确权限说明。
- 新增 17 项离线测试和 GitHub Actions 校验工作流；两个工作流均通过 actionlint 1.7.12。

## v2.0.0

- 源码同步改为 `read-tree` 快照对齐，保留 Fork 自己的 `.github/workflows/`。

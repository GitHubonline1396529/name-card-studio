# 待办

本页记录尚未完成的工作，完成一项就删除对应条目，不保留历史。最近更新：2026-11-18。

## 进行中

多用户网页服务改造：设计与决策已定稿，按[多用户改造计划](multiuser-plan.md)分阶段实施，完成一项勾选一项。

## 待办

| 优先级 | 事项 | 范围 | 验收标准 | 关联页面 |
|---|---|---|---|---|
| P1 | 模型配置模块整改 | `web/models.js`、`src/providers/` | 界面与字段定稿，文档同步更新 | [模型配置](../usage/webui-models.md) |
| P2 | 一张名片多家公司 | `src/storage/`、`src/export/`、`src/config.py` | `entry_index` 参与导出与 Excel 列，旧数据可兼容 | [数据格式](../reference/data-format.md) |
| P2 | 按计划初始化 Git 与提交规范 | 仓库根目录、`docs/development/` | 合并 GitHub 标准 `.gitignore`、统一 LF、完成首次提交与 `v0.1.0a1` 标签，并按规范收口版本与 CHANGELOG | [Git 与发布](git-workflow.md) |

## 维护约定

1. 每条必须可验收，写清范围与完成标准，不写「优化体验」这类无法判断的条目。
2. 优先级只用 P0、P1、P2 三档。
3. 完成即删，不在这里累积历史。
4. 超过一个月没有推进又未排期的条目，删掉或写明挂起原因。
5. 改动涉及页面职责或数据流时，按[文档工作流](docs-workflow.md)同步导航与索引。

## 相关页面

- [多用户改造计划](multiuser-plan.md)：多用户网页服务的决策、任务与验收标准。
- [关于开发文档](about-docs.md)：代码改动与文档的对应关系。
- [文档工作流](docs-workflow.md)：新增页面、锚点规则与构建命令。
- [编码规范](coding-conventions.md)：代码、文档与提交的规范条文。

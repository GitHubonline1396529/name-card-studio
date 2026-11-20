# 待办

本页记录尚未完成的工作，完成一项就删除对应条目，不保留历史。最近更新：2026-11-19。

## 进行中

目前没有正在进行的事项。

## 待办

| 优先级 | 事项 | 范围 | 验收标准 | 关联页面 |
|---|---|---|---|---|
| P1 | 模型配置模块整改 | `web/models.js`、`src/providers/` | 界面与字段定稿，文档同步更新 | [模型配置](../usage/webui-models.md) |
| P2 | 一张名片多家公司 | `src/storage/`、`src/export/`、`src/config.py` | `entry_index` 参与导出与 Excel 列，旧数据可兼容 | [数据格式](../reference/data-format.md) |
| P2 | 卡片归属转移 | `src/storage/`、`src/web/routes/cards.py` | 离职账号的卡片可转给他人，权限与归属同步更新 | [用户管理](../usage/webui-users.md) |
| P2 | 审计日志与只读审计页面 | `src/auth/`、`src/web/routes/` | 关键操作可追溯，审计页只读且仅管理员可见 | [账号与权限](../usage/auth.md) |
| P2 | 服务端筛选与分页 | `src/web/routes/cards.py`、`web/data-view.js` | 筛选与分页由服务端完成，浏览器不再一次加载全部卡片 | [数据视图](../usage/webui-data-view.md) |
| P2 | 退出所有设备与记住我 | `src/auth/`、`web/login.js` | 用户可主动结束其他会话，可选延长登录 | [账号与权限](../usage/auth.md) |
| P2 | WebUI 内重启服务 | `src/cli.py`、`src/web/runtime.py`、`web/settings.js` | 端口或监听地址变化后可在页面重启，任务与登录状态可控，失败时回滚旧监听 | [应用配置](../usage/webui-settings.md) |

## 维护约定

1. 每条必须可验收，写清范围与完成标准，不写「优化体验」这类无法判断的条目。
2. 优先级只用 P0、P1、P2 三档。
3. 完成即删，不在这里累积历史。
4. 超过一个月没有推进又未排期的条目，删掉或写明挂起原因。
5. 改动涉及页面职责或数据流时，按[文档工作流](docs-workflow.md)同步导航与索引。

## 相关页面

- [Git 与发布](git-workflow.md)：分支、提交、版本、发布与托管后的启用步骤。
- [账号与权限](../usage/auth.md)：登录、角色与归属规则。
- [关于开发文档](about-docs.md)：代码改动与文档的对应关系。
- [文档工作流](docs-workflow.md)：新增页面、锚点规则与构建命令。
- [编码规范](coding-conventions.md)：代码、文档与提交的规范条文。

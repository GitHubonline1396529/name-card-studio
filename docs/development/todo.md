# 待办

本页记录尚未完成的工作，完成一项就删除对应条目，不保留历史。最近更新：2026-12-09。

## 进行中

目前没有正在进行的事项。

## 待办

打包成 EXE、通过桌面快捷方式启动是目标形态。面向最终使用者的条目按「不会打开终端、也不会传启动参数」的前提设计，命令行只保留给开发者与自动化。

| 优先级 | 事项 | 范围 | 验收标准 | 关联页面 |
|---|---|---|---|---|
| P1 | 无控制台启动体验 | `src/cli.py`、打包脚本 | 端口已占用时打开已有实例并退出；其他启动失败弹原生提示；重复双击不报错 | [部署与并发](../usage/deployment.md) |
| P1 | 模型配置模块整改 | `web/models.js`、`src/providers/` | 界面与字段定稿，文档同步更新 | [模型配置](../usage/webui-models.md) |
| P2 | 一张名片多家公司 | `src/storage/`、`src/export/`、`src/config.py` | `entry_index` 参与导出与 Excel 列，旧数据可兼容 | [数据格式](../reference/data-format.md) |
| P2 | 上传者归属转移 | `src/storage/`、`src/web/routes/cards.py` | 改写 `created_by` 把离职账号的上传者身份转给他人；合作业务员已提供客户归属与删除权，但不会改写上传者 | [用户管理](../usage/webui-users.md) |
| P2 | 审计日志与只读审计页面 | `src/auth/`、`src/web/routes/` | 关键操作可追溯，审计页只读且仅管理员可见 | [账号与权限](../usage/auth.md) |
| P2 | 服务端筛选与分页 | `src/web/routes/cards.py`、`web/data-view.js` | 筛选与分页由服务端完成，浏览器不再一次加载全部卡片 | [数据视图](../usage/webui-data-view.md) |
| P2 | 退出所有设备与记住我 | `src/auth/`、`web/login.js` | 用户可主动结束其他会话，可选延长登录 | [账号与权限](../usage/auth.md) |
| P2 | WebUI 内重启服务 | `src/cli.py`、`src/web/runtime.py`、`web/settings.js` | 端口或监听地址变化后可在页面重启，任务与登录状态可控，失败时回滚旧监听 | [应用配置](../usage/webui-settings.md) |
| P2 | 前端关键流程 E2E | `tests/web/`、Playwright | 登录、上传、详情与复核在 CI 中自动走查，不依赖真实 OCR 模型 | [测试](testing.md) |
| P2 | 归档页「手机访问」入口 | `web/index.html`、`web/settings.js` | 归档页可直接开启共享并显示二维码；非 `su` 点击时给出明确提示 | [名片归档](../usage/webui-archive.md) |
| P2 | 防火墙引导与可信网络 | `src/core/network.py`、安装包 | 开启共享时提示防火墙设置；可选按 Wi-Fi 名称决定是否自动开启 | [部署与并发](../usage/deployment.md) |
| P2 | 六位验证码本机确认 | `src/cli.py`、`src/web/routes/settings.py` | 需要本机管理通道，暂挂起；等有托盘或本机命令行入口时再评估 | [应用配置](../usage/webui-settings.md) |
| P2 | 评估 GitHub merge queue | `.github/workflows/`、GitHub 设置 | PR 与队列头组合验证，`main` 保持线性；两周复盘后决定是否启用 | [Git 与发布](git-workflow.md) |

## 维护约定

1. 每条必须可验收，写清范围与完成标准，不写「优化体验」这类无法判断的条目。
2. 优先级只用 P0、P1、P2 三档。
3. 完成即删，不在这里累积历史。
4. 超过一个月没有推进又未排期的条目，删掉或写明挂起原因。
5. 改动涉及页面职责或数据流时，按[文档工作流](docs-workflow.md)同步导航与索引。

## 相关页面

- [Git 与发布](git-workflow.md)：分支、提交、版本、发布与托管规则。
- [账号与权限](../usage/auth.md)：登录、角色与归属规则。
- [关于开发文档](about-docs.md)：代码改动与文档的对应关系。
- [文档工作流](docs-workflow.md)：新增页面、锚点规则与构建命令。
- [编码规范](coding-conventions.md)：通用原则、语言边界与规范分页索引。

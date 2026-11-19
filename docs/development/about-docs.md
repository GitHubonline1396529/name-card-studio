# 关于开发文档

本项目把开发文档看作代码的一部分，而不是代码写完之后的附属产物。原因很直接：API 参考由 docstring 自动生成，数据格式是用户数据的兼容性契约，环境配置与排障步骤只能靠文档传递。文档不同步，代码就等于只完成了一半。

## 为什么重要

- **API 文档直接来自 docstring**：`mkdocs.yml` 用 mkdocstrings 抽取公开符号的 docstring 生成[API 参考](api-reference.md)。缺 docstring 的符号在页面上是空白，读者看到的是“这个函数不存在说明”，而不是“作者偷懒”。
- **`meta.json` 与 Excel 列序是兼容性契约**：[数据格式](../reference/data-format.md)记录字段含义与顺序，58 张真实卡片的可迁移性依赖它。改了结构却不更新文档，下一个人只能靠读代码反推。
- **人和 AI 助手共用同一入口**：`AGENTS.md` 只放摘要与索引，规范正文在[编码规范](coding-conventions.md)，写作方法在[文档工作流](docs-workflow.md)。入口过期会把后续所有改动带偏。
- **文档能被构建检验**：`mkdocs build --strict` 会让缺失页面、失效引用、未登记 nav 直接失败。文档写得对不对需要人判断，但“有没有断”机器能判断。

## 代码与文档的对应关系

改动代码时按下表找到需要同步的页面。表中没有覆盖的改动，按“读者会因此困惑吗”来判断。

| 代码改动 | 必须同步的文档 |
|---|---|
| 新增或修改 HTTP 路由与请求字段 | [API 参考](api-reference.md) 的 HTTP 接口表 |
| 新增领域异常或改变状态码映射 | [API 参考](api-reference.md) 的错误约定表 |
| 新增或改名状态常量 | [API 参考](api-reference.md) 的状态常量表、[名片归档](../usage/webui-archive.md#状态含义) 的状态含义表 |
| 修改公开类、函数、方法的签名或行为 | 对应 docstring，然后重新构建 API 页 |
| 修改 `meta.json` 字段、目录结构或 Excel 列序 | [数据格式](../reference/data-format.md)，并补护栏测试 |
| 新增或调整 CLI 子命令与参数 | [命令行](../usage/cli.md) |
| 新增 Python 依赖或改变安装、启动步骤 | [快速开始](../usage/quickstart.md) |
| 修改前端交互、拖拽规则、按钮行为 | [名片归档](../usage/webui-archive.md)、[数据视图](../usage/webui-data-view.md)、[模型配置](../usage/webui-models.md)、[用户管理](../usage/webui-users.md) 与 [应用配置](../usage/webui-settings.md) |
| 修改登录、会话、角色或删除归属规则 | [账号与权限](../usage/auth.md)、[用户管理](../usage/webui-users.md) 与 [API 参考](api-reference.md) |
| 修改公司业务规则或客户口径 | [业务逻辑](../business/index.md)，必要时同步 [数据视图](../usage/webui-data-view.md) |
| 新增或修改配置项 | [全局配置](../reference/app-config.md) 与 [Provider 配置](../reference/providers.md)，必要时同步 [常见问题](../usage/troubleshooting.md) |
| 修改分层、模块职责或数据流 | [架构与数据流](architecture.md) |
| 修改规范条文本身 | [编码规范](coding-conventions.md)，必要时同步 [Docstring 示例](docstring-guide.md) |
| 修改 Git 流程、分支、版本或发布方式 | [Git 与发布](git-workflow.md) |
| 调整项目定位、适用范围或当前限制 | 根目录 `README.md` 与[首页](../index.md) |
| 新增用户可见变更 | 初始化 Git 后写入根目录 `CHANGELOG.md`，发版时同步版本标题与标签 |
| 新增文档页面 | `mkdocs.yml` 的 `nav`，以及 [文档工作流](docs-workflow.md) 中的目录表 |
| 规划中的改动或明确的技术债 | [待办](todo.md)，完成后删除条目并同步正式页面 |
| 新增测试文件或改变测试约定 | [测试](testing.md) |

## 更新时机

1. 文档更新与代码改动在同一次改动内完成，不拆成“以后补”。
2. 顺序是先改代码与 docstring，再改受影响页面，最后跑严格构建。
3. 改动涉及兼容性约定时，先更新文档与测试，再改实现，避免中途产生无法回滚的数据格式。
4. 改动被放弃时，同步撤回文档改动，不留描述不存在功能的段落。
5. 无法一次写完的文档，先写清涉及的页面与缺口并告知维护者，不留在口头约定里。

## 完成标准

| 项目 | 通过标准 |
|---|---|
| docstring | 新增与改动的公开符号都有英文 docstring，`Args:` 与签名一致 |
| 交叉引用 | 站内链接与中文锚点可点击，`mkdocs build --strict` 无警告 |
| 排版 | 一段一行，无 ASCII art，无全角括号，代码块标注语言 |
| 事实 | 命令可直接复制运行，字段名、路径、状态值与代码一致 |
| 入口 | 新页面已登记 nav，`AGENTS.md` 索引已指向它 |

验证命令，假定已激活虚拟环境：

```powershell
python -m mkdocs build --strict
python -m ruff check .
python -m pytest
```

## 相关页面

- [编码规范](coding-conventions.md)：docstring 与 Markdown 的条文。
- [文档工作流](docs-workflow.md)：新增页面、锚点规则、API 参考写法。
- [Docstring 示例](docstring-guide.md)：五类对象的正例与错误对照。
- [测试](testing.md)：测试的命名与 docstring 要求。

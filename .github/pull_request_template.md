## 改动内容

<!-- 一句话说明这个 PR 解决什么问题。 -->

## 关联 issue

<!-- 例如 Closes #12；没有就写“无”。 -->

## 验证方式

- [ ] `ruff format --check .`
- [ ] `ruff check .`
- [ ] `pytest`
- [ ] `mkdocs build --strict`
- [ ] 涉及 OCR 或样例名片时已跑 `pytest -m slow`

补充说明：

## 影响范围

- [ ] 数据格式或 Excel 列序
- [ ] HTTP 接口或 CLI
- [ ] 配置项或默认值
- [ ] 登录、权限或归属规则
- [ ] 第三方依赖或许可证

## 检查

- [ ] 没有提交真实名片、真实联系人、密钥或运行时配置
- [ ] 已同步更新对应文档与 `CHANGELOG.md`
- [ ] 提交信息符合 Conventional Commits，标题与正文为英文

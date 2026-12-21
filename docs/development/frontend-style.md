# 前端规范

本页约束 `web/` 下的 JavaScript、HTML、CSS，以及 `tests/web/` 下的前端测试。目标是让 WebUI 保持无构建步骤、可读、可测试，并与 Python 侧的注释、命名与安全口径一致。

## 适用范围

| 路径 | 内容 |
|---|---|
| `web/*.js` | 浏览器 ES module，直接由 FastAPI 静态托管 |
| `web/*.html` | 两个入口页面：归档页与登录页 |
| `web/style.css` | 全站样式、设计令牌与响应式规则 |
| `tests/web/*.test.js` | Vitest + jsdom 单元测试 |
| `package.json`、`eslint.config.js` 等 | 前端检查工具配置 |

仓库工具链配置文件的文件头、注释语言与 80 列规则见 [仓库文件与配置](repository-files.md)。

前端不引入 bundler、TypeScript 或框架。`web/` 源码就是部署内容，静态路径继续由 `src/web/assets.py` 生成构建号。

## 环境要求

- Node.js 24.15 及以上，npm 随 Node 安装；仓库根目录 `.nvmrc` 固定为 24，CI 使用同一主版本。
- Node 只用于前端开发与 CI，不是项目运行时依赖；部署 WebUI 不需要 Node。
- 只改 Python、文档或配置时，可以跳过 Node，继续使用现有 Python 工具链。
- 修改 `web/` 后，提交前至少运行一次 `npm run check`。
- 前端检查不接入 `.pre-commit-config.yaml`，避免只改 Python 的贡献者被 Node 环境阻塞；npm scripts 与 CI 是强制入口。

## 工具链

| 工具 | 作用 | 配置 |
|---|---|---|
| ESLint | JavaScript 语法、未使用变量、危险 API 与 JSDoc | `eslint.config.js` |
| Prettier | JS/HTML/CSS/JSON 格式化 | `.prettierrc.json` |
| Stylelint | CSS 正确性与重复选择器 | `.stylelintrc.json` |
| html-validate | HTML 结构、重复 ID、表单与可访问性 | `.htmlvalidate.json` |
| Vitest + jsdom | 纯函数与 DOM 行为测试 | `vitest.config.js` |

格式化统一为 2 空格、双引号、分号、80 列。Prettier 的 `trailingComma` 使用 `es5`，避免给 HTML 内联的旧内核启动脚本引入函数参数尾逗号。

## JavaScript

- 使用 ES2022 与 ES module；浏览器目标为现代 Chrome、Edge、Safari 与 Firefox。
- 默认用 `const`，需要重新赋值才用 `let`，禁止 `var`。
- 使用 `===` 与 `!==`；不要依赖隐式类型转换。
- 条件体必须加花括号；提前返回优于深层嵌套。
- 函数名用动词开头，布尔值用 `is`、`has`、`can`、`should` 开头，常量用 `UPPER_SNAKE_CASE`。
- 导入顺序固定：先共享工具 `shared.js`，再跨模块状态，最后当前视图依赖；同一组内保持可读，不强制字母序。
- 请求统一走 `shared.js` 的 `api()`；它负责 CSRF、`401` 跳转与错误对象。只有 `shared.js` 与登录前的 `login.js` 可以直接调用 `fetch`。
- 瞬时反馈用 `toast()`，破坏性操作可以用 `confirm()`；禁止 `alert()` 与 `prompt()`。
- 捕获异常后必须处理或明确注释为什么忽略，例如 `catch (_) { /* ignore */ }`。
- 纯数据变换放进 `web/*-model.js`，不依赖 DOM，便于单元测试。

### DOM 与渲染

- 单个元素查询统一用 `shared.js` 的 `$()`。
- 纯文本写入用 `textContent`；需要结构时才用 `innerHTML`。
- 所有动态 HTML 插值必须经过 `esc()`，包括属性值。
- 事件监听在初始化时绑定一次，避免重复绑定；动态行使用事件委托。
- 图标按钮必须有 `aria-label`；打开抽屉或对话框后把焦点放到第一个可操作元素，关闭后恢复焦点。

### JSDoc

- 每个导出函数写英文 JSDoc，至少包含一句话摘要。
- 有参数时写 `@param {type} name - description.`；有返回值时写 `@returns {type} description.`。
- 参数类型写 JavaScript 类型，例如 `{string}`、`{boolean}`、`{object}`、`{Promise<void>}`。
- 内部函数只在行为不直观时写英文注释；注释解释“为什么”，不复述代码。
- 模块第一行写一句英文摘要，说明该文件的职责。

示例：

```javascript
/**
 * Reload the card list and keep the current selection when possible.
 *
 * @param {object} [options] - Refresh options.
 * @param {boolean} [options.refreshDetail] - Reload the selected card.
 * @returns {Promise<void>} Resolves after the list is rendered.
 */
export async function refreshDataView(options = {}) {
  const { refreshDetail = false } = options;
}
```

## HTML

- 使用 `<!doctype html>`、`lang="zh-CN"`，`charset` 与 `viewport` 放在 `<head>` 最前。
- 每个可见视图只有一个一级标题；归档页的品牌名与状态文本不使用标题元素，登录页的品牌名可作为页面唯一 h1，正文从二级标题开始，层级不跳级。
- 使用语义化元素：导航用 `<nav>`，主内容用 `<main>`，独立内容用 `<section>`。
- 按钮必须写 `type`，非提交按钮用 `type="button"`，提交按钮用 `type="submit"`；JS 模板生成的按钮同样遵守。
- 输入框必须写 `type`；文本输入使用 `type="text"`。
- 图标按钮、关闭按钮与只显示图形的链接必须有 `aria-label`。
- 图片必须有 `alt`；装饰性图片写空 `alt=""`。
- 禁止内联事件属性与内联 `style`。
- 静态资源路径使用 `__STATIC_PREFIX__/...`，不硬编码 `/static/` 或构建号。
- 同一页面内 ID 唯一；JS 钩子优先用 `data-*`，样式钩子用 class。

### 旧内核启动脚本豁免

`web/boot-errors.js` 与两个 HTML 中的预加载主题脚本必须在模块加载失败时仍能运行，因此保留 ES5 写法，并允许使用 `var`。这是 ESLint 的唯一 ES5 豁免；其他 `.js` 文件不得退回 ES5。

### SPA 隐藏面板豁免

`.htmlvalidate.json` 关闭了 `unique-landmark` 与 `hidden-focusable`。页面里有多个由 JS 切换的隐藏视图和对话框，静态检查看不到当前可见状态；可见面板仍按语义元素、唯一主内容和焦点管理编写。`doctype-style` 与 `void-style` 调整为 Prettier 的输出风格，避免格式化与校验互相冲突。

## CSS

- 颜色、阴影、圆角、间距等设计令牌集中在 `:root`；暗色主题在 `:root[data-theme="dark"]` 中覆盖。
- 新增颜色必须同时提供亮色与暗色值，不能在组件里直接写新的十六进制颜色。
- 类名使用 kebab-case；不使用 ID 选择器做样式。
- 状态类沿用现有词汇，例如 `hidden`、`active`、`dragover`；不要为同一状态另造新名字。
- `!important` 只允许 `.hidden` 工具类使用。
- 响应式断点沿用 `960px`、`720px` 与 `prefers-reduced-motion`，新增断点前先更新 [架构与数据流](architecture.md)。
- 样式文件按“设计令牌、基础、布局、组件、状态、响应式”分段，段标题用英文。

## 注释与用户文本

- 前端文件头、行内注释、JSDoc 一律英文。
- 用户可见文本继续中文，并遵守中文排版：中文与英文、数字之间留 1 个空格。
- 同一提示在多个模块复用时抽到共享位置；一次性标签留在对应模板或渲染函数附近。
- 不新增 Emoji、ASCII art 或文件头版本号。

## 安全

- 动态 HTML 插值必须 `esc()`，纯文本优先 `textContent`。
- 禁止 `eval`、`new Function`、`document.write` 与 `javascript:` 链接。
- 用户输入网址只允许 `http:` 与 `https:`。
- 不在 `localStorage` 保存令牌、密码、API Key 或卡片内容。
- 不把绝对路径、配置路径或日志路径写进页面。
- 详细规则见 [安全与路径脱敏](security.md)。

## 测试

- 测试文件放在 `tests/web/`，文件名以 `.test.js` 结尾。
- 使用 Vitest，DOM 测试运行在 jsdom 环境。
- 测试描述用英文，例如 `it("escapes HTML special characters")`。
- 优先测试纯函数与可观察的 DOM 输出，不做整页快照。
- 不连接真实后端；需要网络时模拟 `fetch`，需要计时器时使用 fake timers。
- 新增 `web/*-model.js` 中的纯逻辑必须补测试；只改样式或文案时，按 [测试](testing.md) 的手动清单走查。
- 测试不得读写真实 `data/`、`input/`、`output/` 或 `config/*.yaml`。

## 命令

以下命令在仓库根目录执行：

```powershell
npm ci
npm run check
npm run format
npm run test
```

| 命令 | 用途 |
|---|---|
| `npm ci` | 按 `package-lock.json` 安装开发依赖 |
| `npm run lint` | ESLint、Stylelint 与 html-validate |
| `npm run format:check` | 检查 Prettier 格式 |
| `npm run test` | 运行 Vitest |
| `npm run check` | 依次执行 lint、格式检查与测试 |
| `npm run format` | 写入格式化结果 |

## 相关页面

- [编码规范](coding-conventions.md)：语言边界、通用原则与全量验证；
- [架构与数据流](architecture.md)：前端模块职责与 WebUI 布局；
- [测试](testing.md)：测试命令、手动走查与夹具；
- [安全与路径脱敏](security.md)：XSS、CSRF、密钥与路径规则；
- [名片归档](../usage/webui-archive.md)、[数据视图](../usage/webui-data-view.md)、[模型配置](../usage/webui-models.md)、[用户管理](../usage/webui-users.md)、[应用配置](../usage/webui-settings.md)：交互说明。

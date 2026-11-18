# 数据格式

## 卡片目录

| 路径 | 内容 |
|---|---|
| `data/cards/<首图SHA256>/` | 一张名片一个目录，目录名即卡片 ID |
| `data/cards/<id>/meta.json` | 唯一数据源，记录状态、图片、字段与 LLM 元信息 |
| `data/cards/<id>/images/<图片SHA256>.jpg` | 原图，按内容摘要命名 |
| `data/cards/<id>/thumbs/<图片SHA256>.jpg` | 缩略图，供网格展示 |
| `data/cards/<id>/ocr/<图片SHA256>.json` | 每图的 OCR 行、置信度、二维码 |
| `data/cards/<id>/ocr/combined.txt` | 多图去重合并后的文本 |
| `data/cards/<id>/result.json` | 最近一次 LLM 原始输出加合并结果 |
| `data/index.json` | 图片 SHA256 到卡片 ID 的映射 |
| `data/trash/` | 删除的卡片与图片，不物理销毁 |

约定：

- 目录名即第一张上传图片的 SHA256，也是 Excel 第一列。
- 同一张图重复上传会命中 `index.json`，不会新建卡片。
- `entries` 是数组，当前只有 1 条，`entry_index` 预留给未来的「一张名片多家公司」。
- 删除的图片与卡片不物理销毁，统一移入 `data/trash/`。
- `meta.json` 用临时文件加原子替换写入，断电不会写坏。
- `llm.backend` 保存 Provider ID，`llm.provider_name` 保存展示名称；旧卡片缺 `provider_name` 时导出仍按 `backend` 展示。
- `llm.preferred_language` 记录本次抽取使用的字段语言偏好；旧卡片缺该字段时按未知处理。
- `qr_wx` 保存的是二维码里解码出的微信链接，多行表示多个二维码；数据视图按行实时生成二维码图片，不把图片写入 `data/`。
- `wechat_contact` 与 `nature` 是卡片级手工跟进字段，由数据视图写入，不参与 OCR 或 LLM 抽取，重跑识别不会覆盖。旧卡片缺这两个字段时按「未标记」处理，第一次编辑时一起写回。`wechat_contact` 取值为 `已加`、`待通过`、`已拒绝`、`未加`、`未标记`，`nature` 取值为 `已是客户`、`已是供应商`、`潜在客户`、`潜在供应商`、`无契机`、`未标记`。
- `reviewed` 与 `reviewed_at` 记录人工复核状态。已复核时 `entries[].review_reasons` 仍保留在 `meta.json`，但 API 与 Excel 按「无复核原因」处理；切回未复核后自动恢复。
- 给已复核卡补图或删图会自动把 `reviewed` 置回 `false`。
- 标记已复核时，若状态为 `stale`、`failed` 或 `ocr_failed`，会归一为 `done` 并清空 `errors`；切回未复核不会恢复原状态。

## `meta.json` 示例

```json
{
  "id": "<首图SHA256>",
  "status": "done",
  "created_at": "2026-11-17T13:36:47+08:00",
  "label": "张伟 · 上海斗鹰国际物流有限公司",
  "single_confirmed": true,
  "wechat_contact": "未标记",
  "nature": "潜在客户",
  "reviewed": false,
  "reviewed_at": "",
  "images": [
    {
      "sha256": "...",
      "file": "images/....jpg",
      "ocr_status": "done",
      "ocr_mean": 0.98
    }
  ],
  "entries": [
    {
      "entry_index": 1,
      "name": "张伟",
      "company": "上海斗鹰国际物流有限公司",
      "title": "销售",
      "mobile": "13800138000",
      "address": "...",
      "confidence": 0.89,
      "needs_review": false,
      "review_reasons": []
    }
  ],
  "llm": {
    "backend": "siliconflow",
    "provider_name": "硅基流动",
    "model": "XingChenAGI/Xing4.0-29B",
    "prompt_version": "v8",
    "preferred_language": "zh"
  }
}
```

## Excel 列

「名片字段」表按以下顺序排列：

`ID`、姓名、公司、部门、职位、手机、座机、传真、邮箱、网址、微信、微信二维码类型、微信二维码、地址、公司主营业务、微信联系状态、性质、`图片数`、`图片`、`置信度`、`需复核`、`复核原因`、`识别时间`、`模型`、`重复`

说明：

- `图片` 一行一个相对路径，第一条是可点击的超链接。
- `微信二维码` 只存链接本身，类型单独放在 `微信二维码类型`。
- `微信联系状态` 与 `性质` 来自卡片级手工标记，没有设置过时导出「未标记」。
- `需复核=是` 整行标黄，`重复=是` 标橙，只标记不删数据。已复核卡固定导出 `需复核=否`，`复核原因` 留空。
- 工作表 `OCR原文` 按 `ID + 图片` 排列，每张图一段文本。

字段顺序由 `src/config.py` 的 `FIELDS`、`RULE_FIELDS`、`LLM_FIELDS`、`EXPORT_HEADERS` 决定，**不要随意改动**。

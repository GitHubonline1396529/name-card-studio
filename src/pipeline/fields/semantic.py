"""Rule patterns for semantic fields and contact labels."""

from __future__ import annotations

import re

LABEL_FAX = r"(?:传真|FAX|Fax|fax)"
LABEL_WECHAT = r"(?:微信|WeChat|Wechat|wechat|VX|vx|WX)"
FAX_RE = re.compile(LABEL_FAX + r"\s*[:：]?\s*([+\d][\d\s\-]{5,20}\d)")
WECHAT_RE = re.compile(
    LABEL_WECHAT + r"\s*[:：]?\s*([A-Za-z][A-Za-z0-9_\-]{4,19})"
)

DEPT_RE = re.compile(
    r"(事业部|部门|销售[一二三四五六七八九十\d]*部|业务部|市场部|技术部|研发部|"
    r"人力资源部|采购部|财务部|运营部|客服部|商务部|渠道部|物流部|产品部|设计部|"
    r"人事部|行政部|大客户部|Development|Marketing|Sales|Engineering|"
    r"Human Resources|Finance|Operations)",
    re.I,
)
TITLE_RE = re.compile(
    r"(经理|总监|主管|工程师|主任|总裁|董事长|董事|总经理|副总|CEO|CTO|CFO|COO|CMO|"
    r"合伙人|顾问|专员|设计师|架构师|分析师|研究员|销售|代表|院长|所长|校长|"
    r"老师|教授|律师|记者|编辑|制片人|创始人|联合创始人|"
    r"Manager|Director|Engineer|President|Founder|Partner|Consultant|Specialist|"
    r"Analyst|Designer|Executive|Officer|Head)",
    re.I,
)
COMPANY_RE = re.compile(
    r"(有限公司|有限责任公司|股份有限公司|公司|集团|工作室|事务所|研究院|研究所|"
    r"中心|大学|学院|医院|银行|证券|律所|工厂|厂|商行|门店)"
)
CJK_ONLY_RE = re.compile(r"^[\u4e00-\u9fa5·]{2,4}$")

# 公司/职位等关键词行不可能是人名
NAME_STOPWORDS = (
    "公司",
    "有限",
    "集团",
    "科技",
    "中心",
    "大学",
    "学院",
    "部门",
    "经理",
    "总监",
    "顾问",
    "客服",
    "地址",
    "电话",
    "手机",
    "邮箱",
    "网址",
    "微信",
    "传真",
    "欢迎",
    "业务",
    "产品",
    "服务",
    "方案",
    "合作",
)

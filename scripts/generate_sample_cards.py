"""Generate a fictional double-sided business-card sample set.

Each of the 30 fictional people gets a matching front and back image with a
different layout, mixed languages and deliberately odd edge cases. The script
writes flat JPEG files and a ``labels.json`` next to them for later manual
import or evaluation:

    python scripts/generate_sample_cards.py
    python scripts/generate_sample_cards.py --out samples --seed 7

Output files are named ``card_<NN>_<slug>_front.jpg`` and
``card_<NN>_<slug>_back.jpg`` so both sides stay together by name. All names,
companies, phone numbers, addresses and QR payloads are fictional.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT / "tests"
for _entry in (str(ROOT), str(TESTS_DIR)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import card_factory as cf

CARD_W, CARD_H = 900, 570
VERTICAL_W, VERTICAL_H = 570, 900
DEFAULT_SEED = 20261221

CONTACT_ORDER = (
    "mobile",
    "landline",
    "fax",
    "email",
    "website",
    "wechat",
    "address",
)

QR_KINDS = {
    "personal": "个人微信",
    "enterprise": "企业微信",
    "website": "官网",
}

CONTACT_LABELS: dict[str, dict[str, str]] = {
    "zh": {
        "mobile": "手机",
        "landline": "电话",
        "fax": "传真",
        "email": "邮箱",
        "website": "网址",
        "wechat": "微信",
        "address": "地址",
    },
    "en": {
        "mobile": "Mobile",
        "landline": "Tel",
        "fax": "Fax",
        "email": "Email",
        "website": "Web",
        "wechat": "WeChat",
        "address": "Address",
    },
    "es": {
        "mobile": "Móvil",
        "landline": "Teléfono",
        "fax": "Fax",
        "email": "Email",
        "website": "Web",
        "wechat": "WeChat",
        "address": "Dirección",
    },
    "fr": {
        "mobile": "Mobile",
        "landline": "Tél",
        "fax": "Fax",
        "email": "Email",
        "website": "Web",
        "wechat": "WeChat",
        "address": "Adresse",
    },
    "ja": {
        "mobile": "携帯",
        "landline": "電話",
        "fax": "FAX",
        "email": "メール",
        "website": "Web",
        "wechat": "WeChat",
        "address": "住所",
    },
    "ko": {
        "mobile": "휴대폰",
        "landline": "전화",
        "fax": "팩스",
        "email": "이메일",
        "website": "웹사이트",
        "wechat": "위챗",
        "address": "주소",
    },
}

QR_LABELS = {
    "zh": {
        "personal": "微信",
        "enterprise": "企业微信",
        "website": "官网",
    },
    "en": {
        "personal": "WeChat",
        "enterprise": "WeCom",
        "website": "Website",
    },
}

_FONT_FILES: dict[tuple[str, bool], list[tuple[str, int | None]]] = {
    ("sans", False): [
        (r"C:\Windows\Fonts\arial.ttf", None),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", None),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", None),
    ],
    ("sans", True): [
        (r"C:\Windows\Fonts\arialbd.ttf", None),
        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", None),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    ],
    ("serif", False): [
        (r"C:\Windows\Fonts\georgia.ttf", None),
        ("/System/Library/Fonts/Supplemental/Georgia.ttf", None),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", None),
    ],
    ("serif", True): [
        (r"C:\Windows\Fonts\georgiab.ttf", None),
        ("/System/Library/Fonts/Supplemental/Georgia Bold.ttf", None),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", None),
    ],
    ("mono", False): [
        (r"C:\Windows\Fonts\consola.ttf", None),
        ("/System/Library/Fonts/Supplemental/Consolas.ttf", None),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", None),
    ],
    ("mono", True): [
        (r"C:\Windows\Fonts\consolab.ttf", None),
        ("/System/Library/Fonts/Supplemental/Consolas Bold.ttf", None),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", None),
    ],
    ("cjk", False): [
        (r"C:\Windows\Fonts\msyh.ttc", 0),
        (r"C:\Windows\Fonts\simhei.ttf", None),
        (r"C:\Windows\Fonts\simsun.ttc", 0),
        ("/System/Library/Fonts/PingFang.ttc", 0),
        ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
        ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
    ],
    ("cjk", True): [
        (r"C:\Windows\Fonts\msyhbd.ttc", 0),
        (r"C:\Windows\Fonts\simhei.ttf", None),
        (r"C:\Windows\Fonts\msyh.ttc", 0),
        ("/System/Library/Fonts/PingFang.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    ],
    ("song", False): [
        (r"C:\Windows\Fonts\simsun.ttc", 0),
        (r"C:\Windows\Fonts\simfang.ttf", None),
        (r"C:\Windows\Fonts\msyh.ttc", 0),
        ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 0),
    ],
    ("song", True): [
        (r"C:\Windows\Fonts\simsun.ttc", 0),
        (r"C:\Windows\Fonts\msyhbd.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 0),
    ],
    ("ja", False): [
        (r"C:\Windows\Fonts\YuGothR.ttc", 0),
        (r"C:\Windows\Fonts\meiryo.ttc", 0),
        ("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ],
    ("ja", True): [
        (r"C:\Windows\Fonts\YuGothB.ttc", 0),
        (r"C:\Windows\Fonts\meiryob.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    ],
    ("ko", False): [
        (r"C:\Windows\Fonts\malgun.ttf", None),
        ("/System/Library/Fonts/AppleSDGothicNeo.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ],
    ("ko", True): [
        (r"C:\Windows\Fonts\malgunbd.ttf", None),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
    ],
}


@dataclass(slots=True)
class SampleCard:
    """One fictional card with its identity, split and photo settings.

    Attributes:
        number: Two-digit ordering number in the generated set.
        slug: ASCII file-name slug shared by the front and back images.
        layout: Drawing template name used for both sides.
        name: Display name on the primary side.
        company: Primary company name.
        department: Primary department name.
        title: Primary job title.
        contacts: Mapping of contact keys to display values.
        mark: One- or two-character logo mark.
        accent: RGB accent colour.
        split: Preset name or explicit per-side content settings.
        scene: Photo scene used for both sides; ``scan`` renders flat.
        name_en: Optional English name for bilingual backs.
        company_en: Optional English company name.
        department_en: Optional English department name.
        title_en: Optional English job title.
        qrs: QR tuples of ``(kind, payload, logo)``.
        slogan: Primary slogan.
        slogan_en: Optional English slogan.
        contact_lang: Language for contact labels on the primary side.
        notes: Why the card is interesting or deliberately strange.
        expected_name: Override for the expected normalized name.
        expected_overrides: Field-level overrides for the labels file.
        back_scene: Optional scene override for the back side.
    """

    number: int
    slug: str
    layout: str
    name: str
    company: str
    department: str
    title: str
    contacts: dict[str, str]
    mark: str
    accent: tuple[int, int, int]
    split: str | dict[str, dict[str, Any]]
    scene: str
    name_en: str = ""
    company_en: str = ""
    department_en: str = ""
    title_en: str = ""
    qrs: tuple[tuple[str, str, bool], ...] = ()
    slogan: str = ""
    slogan_en: str = ""
    contact_lang: str = "zh"
    notes: str = ""
    expected_name: str = ""
    expected_overrides: dict[str, str] = field(default_factory=dict)
    back_scene: str = ""


CARD_SPECS: list[SampleCard] = [
    SampleCard(
        number=1,
        slug="zhang_mingyuan",
        layout="classic",
        name="张 明远",
        company="北辰示例科技有限公司",
        company_en="BEICHEN EXAMPLE TECHNOLOGY CO., LTD.",
        department="研发部",
        title="技术总监",
        department_en="R&D",
        title_en="Technical Director",
        contacts={
            "mobile": "138 0013 8001",
            "landline": "010-0000 1001",
            "fax": "010-0000 1002",
            "email": "zhang.mingyuan@example.com",
            "website": "www.example.com/beichen",
            "wechat": "beichen_zhangmy",
            "address": "北京市朝阳区示例路 1 号示例大厦 1201",
        },
        mark="北",
        accent=(24, 74, 160),
        split="identity_front",
        scene="desk_warm",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpL1a2B3c4D5e6F7g8H9",
                True,
            ),
        ),
        slogan="让连接更有温度",
        contact_lang="zh",
        notes="常规中文名片，正面联系方式和背面联系方式拆开。",
    ),
    SampleCard(
        number=2,
        slug="lin_xiaotong",
        layout="top_band",
        name="林晓彤",
        company="沪上示例设计有限公司",
        company_en="SHANGHAI EXAMPLE DESIGN CO., LTD.",
        department="市场部",
        title="品牌经理",
        department_en="Marketing",
        title_en="Brand Manager",
        contacts={
            "mobile": "139 0013 8002",
            "landline": "021-0000 1002",
            "email": "lin.xiaotong@example.com",
            "website": "www.example.com/shdesign",
            "wechat": "shdesign_lin",
            "address": "上海市静安区示例路 5 号创意园 3 楼",
        },
        mark="沪",
        accent=(176, 58, 46),
        split="brand_front",
        scene="scan",
        qrs=(("website", "https://www.example.com/shdesign", False),),
        slogan="设计让日常更有趣",
        contact_lang="zh",
        notes="正面只有品牌与姓名，所有联系方式在背面。",
    ),
    SampleCard(
        number=3,
        slug="chen_siyuan",
        layout="duo",
        name="陈思远",
        name_en="Siyuan Chen",
        company="鹏城示例机器人有限公司",
        company_en="PENGCHENG EXAMPLE ROBOTICS CO., LTD.",
        department="商务拓展部",
        title="商务拓展经理",
        department_en="Business Development",
        title_en="Business Development Manager",
        contacts={
            "mobile": "138 0013 8003",
            "landline": "0755-0000 1003",
            "email": "chensiyuan@example.com",
            "website": "www.example.com/robotics",
            "wechat": "pengcheng_sy",
            "address": "深圳市南山区示例路 2 号机器人产业园 A 座",
        },
        mark="鹏",
        accent=(26, 122, 96),
        split="bilingual",
        scene="desk_gray",
        qrs=(
            (
                "enterprise",
                "https://work.weixin.qq.com/ca/ca1000000000000000000001",
                False,
            ),
            ("website", "https://www.example.com/robotics", False),
        ),
        slogan="智能协作，从一张名片开始",
        slogan_en="Robotics for everyday work.",
        contact_lang="zh",
        notes="正面中文、背面英文，联系方式也分两面。",
    ),
    SampleCard(
        number=4,
        slug="zhao_wenbo",
        layout="diagonal",
        name="赵文博",
        company="西溪示例数据服务有限公司",
        company_en="XIXI EXAMPLE DATA SERVICES CO., LTD.",
        department="销售部",
        title="大客户经理",
        department_en="Sales",
        title_en="Key Account Manager",
        contacts={
            "mobile": "138 0013 8004",
            "landline": "0571-0000 1004",
            "fax": "0571-0000 1005",
            "email": "zhaowenbo@example.com",
            "website": "www.example.com/xixi",
            "wechat": "xixi_zhaowb",
            "address": "杭州市余杭区示例路 6 号数据大厦 8 楼",
        },
        mark="溪",
        accent=(122, 74, 26),
        split="even_split",
        scene="desk_warm",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMwQ2b3C4d5E6f7G8h9J0",
                True,
            ),
            (
                "enterprise",
                "https://work.weixin.qq.com/ca/ca1000000000000000000002",
                False,
            ),
        ),
        slogan="数据说话，服务到人",
        contact_lang="zh",
        notes="联系方式、个人微信与企业微信分散在两面。",
    ),
    SampleCard(
        number=5,
        slug="emily_carter",
        layout="minimal",
        name="Emily Carter",
        company="Northwind Example Labs Ltd.",
        department="Product",
        title="Senior Product Manager",
        contacts={
            "mobile": "+44 7700 900101",
            "landline": "+44 20 7946 0101",
            "email": "emily.carter@example.com",
            "website": "www.example.com/northwind",
            "address": "14 Example Street, London EC1A 1AA",
        },
        mark="N",
        accent=(24, 100, 130),
        split="brand_front",
        scene="scan",
        qrs=(("website", "https://www.example.com/northwind", False),),
        slogan="Research tools for careful teams.",
        contact_lang="en",
        notes="英文极简版式，正面留白，背面集中联系方式。",
    ),
    SampleCard(
        number=6,
        slug="daniel_okafor",
        layout="dark",
        name="Daniel Okafor",
        company="Blue Harbor Example Consulting LLC",
        department="Strategy",
        title="Principal Consultant",
        contacts={
            "mobile": "+1 202-555-0141",
            "landline": "+1 212-555-0142",
            "email": "daniel.okafor@example.com",
            "website": "www.example.com/blueharbor",
            "address": "250 Example Avenue, Suite 400, New York, NY 10001",
        },
        mark="BH",
        accent=(212, 168, 83),
        split="contacts_front",
        scene="fabric_blue",
        qrs=(("website", "https://www.example.com/blueharbor", False),),
        slogan="Clear thinking for complex growth.",
        contact_lang="en",
        notes="深色名片，地址和官网二维码放在背面。",
    ),
    SampleCard(
        number=7,
        slug="sofia_ramirez",
        layout="stamp",
        name="Sofía Ramírez",
        company="Casa Ejemplo Diseño S.L.",
        company_en="Casa Ejemplo Design Studio",
        department="Dirección Creativa",
        title="Directora de Arte",
        department_en="Creative",
        title_en="Art Director",
        contacts={
            "mobile": "+34 600 000 107",
            "landline": "+34 910 000 107",
            "email": "sofia.ramirez@example.com",
            "website": "www.example.com/casa-ejemplo",
            "address": "Calle Ejemplo 12, 28001 Madrid",
        },
        mark="CE",
        accent=(170, 60, 86),
        split="identity_front",
        scene="desk_warm",
        qrs=(("website", "https://www.example.com/casa-ejemplo", False),),
        slogan="Diseño con intención.",
        contact_lang="es",
        notes="西班牙语姓名、重音与地址，混用西语标签。",
    ),
    SampleCard(
        number=8,
        slug="wang_yutong",
        layout="top_band",
        name="王雨桐",
        company="苏州示例精密制造有限公司",
        company_en="SUZHOU EXAMPLE PRECISION MFG. CO., LTD.",
        department="采购部",
        title="采购主管",
        department_en="Procurement",
        title_en="Purchasing Supervisor",
        contacts={
            "mobile": "138 0013 8008",
            "landline": "0512-0000 1008",
            "fax": "0512-0000 1009",
            "email": "wang.yutong@example.com",
            "website": "www.example.com/precision",
            "wechat": "suzhou_wyt",
            "address": "苏州市工业园区示例路 8 号精密制造园 2 号厂房",
        },
        mark="苏",
        accent=(30, 86, 140),
        split="qr_front",
        scene="glare",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpR3c4D5e6F7g8H9j0K1",
                True,
            ),
        ),
        slogan="精密制造，稳定交付",
        contact_lang="zh",
        notes="正面带反光与微信二维码，背面才列具体联系方式。",
    ),
    SampleCard(
        number=9,
        slug="li_chengze",
        layout="classic",
        name="李承泽",
        name_en="Chengze Li",
        company="成都示例云科技有限公司",
        company_en="CHENGDU EXAMPLE CLOUD TECH CO., LTD.",
        department="产品部",
        title="产品经理",
        department_en="Product",
        title_en="Product Manager",
        contacts={
            "mobile": "138 0013 8009",
            "landline": "028-0000 1009",
            "email": "lichengze@example.com",
            "website": "www.example.com/cloud",
            "wechat": "cd_lichengze",
            "address": "成都市高新区示例路 9 号云创中心 15 层",
        },
        mark="云",
        accent=(58, 92, 178),
        split="bilingual",
        scene="desk_gray",
        qrs=(
            (
                "enterprise",
                "https://work.weixin.qq.com/ca/ca1000000000000000000009",
                False,
            ),
        ),
        slogan="让云端工作更简单",
        slogan_en="Cloud tools made simple.",
        contact_lang="zh",
        notes="中英双语，正面中文身份与手机，背面英文身份与其余联系方式。",
    ),
    SampleCard(
        number=10,
        slug="tanaka_misaki",
        layout="top_band",
        name="田中 美咲",
        name_en="Misaki Tanaka",
        company="株式会社サンプル商事",
        company_en="SAMPLE TRADING CO., LTD.",
        department="営業部",
        title="営業課長",
        department_en="Sales",
        title_en="Sales Manager",
        contacts={
            "mobile": "090-0000-1010",
            "landline": "03-0000-1010",
            "fax": "03-0000-1011",
            "email": "tanaka.misaki@example.com",
            "website": "www.example.com/sample-trading",
            "address": "東京都千代田区サンプル 1-2-3 サンプルビル 5F",
        },
        mark="サ",
        accent=(190, 50, 50),
        split="identity_front",
        scene="scan",
        qrs=(("website", "https://www.example.com/sample-trading", False),),
        slogan="誠実な取引を、ともに。",
        contact_lang="ja",
        notes="日文汉字、平假名与片假名公司名。",
    ),
    SampleCard(
        number=11,
        slug="zhou_yajing",
        layout="minimal",
        name="周雅静",
        company="武汉示例生物科技有限公司",
        company_en="WUHAN EXAMPLE BIOTECH CO., LTD.",
        department="人力资源部",
        title="HRBP",
        department_en="Human Resources",
        title_en="HR Business Partner",
        contacts={
            "mobile": "138 0013 8011",
            "landline": "027-0000 1011",
            "email": "zhou.yajing@example.com",
            "website": "www.example.com/biotech",
            "wechat": "wh_zhouyj",
            "address": "武汉市东湖高新区示例路 11 号生物医药园 B3 栋",
        },
        mark="武",
        accent=(18, 120, 110),
        split="even_split",
        scene="desk_warm",
        qrs=(
            (
                "enterprise",
                "https://work.weixin.qq.com/ca/ca1000000000000000000011",
                False,
            ),
        ),
        slogan="以人才驱动创新",
        contact_lang="zh",
        notes="极简居中版式，正反面各承担一半联系方式。",
    ),
    SampleCard(
        number=12,
        slug="oliver_bennett",
        layout="diagonal",
        name="Oliver Bennett",
        company="Example & Co. Architects",
        department="Design Studio",
        title="Associate Architect",
        contacts={
            "mobile": "+44 7700 900112",
            "landline": "+44 161 496 0112",
            "email": "oliver.bennett@example.com",
            "website": "www.example.com/architects",
            "address": "8 Example Quay, Manchester M1 1AA",
        },
        mark="OA",
        accent=(70, 70, 74),
        split="contacts_front",
        scene="fabric_blue",
        qrs=(("website", "https://www.example.com/architects", False),),
        slogan="Buildings that listen.",
        contact_lang="en",
        notes="斜切色块版式，地址与二维码留在背面。",
    ),
    SampleCard(
        number=13,
        slug="wu_haoran",
        layout="dark",
        name="吴浩然",
        company="西安示例新能源有限公司",
        company_en="XI'AN EXAMPLE NEW ENERGY CO., LTD.",
        department="工程部",
        title="电气工程师",
        department_en="Engineering",
        title_en="Electrical Engineer",
        contacts={
            "mobile": "138 0013 8013",
            "landline": "029-0000 1013",
            "fax": "029-0000 1014",
            "email": "wu.haoran@example.com",
            "website": "www.example.com/energy",
            "wechat": "xa_wuhaoran",
            "address": "西安市高新区示例路 13 号新能源产业园 6 号楼",
        },
        mark="西",
        accent=(214, 150, 32),
        split="brand_front",
        scene="scan",
        qrs=(("website", "https://www.example.com/energy", False),),
        slogan="点亮每一度绿色能源",
        contact_lang="zh",
        notes="深色+金色配色，平整扫描，背面放全部信息。",
    ),
    SampleCard(
        number=14,
        slug="mei_lin",
        layout="duo",
        name="Mei Lin",
        name_en="Mei Lin",
        company="示例太平洋贸易（新加坡）有限公司",
        company_en="Example Pacific Trading Pte. Ltd.",
        department="区域销售部",
        title="区域销售总监",
        department_en="Regional Sales",
        title_en="Regional Sales Director",
        contacts={
            "mobile": "+65 8000 1014",
            "landline": "+65 6000 1014",
            "email": "mei.lin@example.com",
            "website": "www.example.com/pacific",
            "wechat": "meilin_sg",
            "address": "88 Example Road, #12-01, Singapore 018989",
        },
        mark="MP",
        accent=(140, 60, 130),
        split="bilingual",
        scene="desk_gray",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpS4d5E6f7G8h9J0k1L2",
                True,
            ),
        ),
        slogan="连接亚太，通达全球",
        slogan_en="Connecting Asia Pacific.",
        contact_lang="zh",
        notes="英文姓名配中文公司，正反两面中英分工。",
    ),
    SampleCard(
        number=15,
        slug="zheng_kexin",
        layout="stamp",
        name="郑可欣",
        company="厦门示例文旅发展有限公司",
        company_en="XIAMEN EXAMPLE CULTURAL TOURISM CO., LTD.",
        department="运营部",
        title="运营专员",
        department_en="Operations",
        title_en="Operations Specialist",
        contacts={
            "mobile": "138 0013 8015",
            "landline": "0592-0000 1015",
            "email": "zheng.kexin@example.com",
            "website": "www.example.com/tourism",
            "wechat": "xm_zhengkx",
            "address": "厦门市思明区示例路 15 号文旅中心 2 楼",
        },
        mark="厦",
        accent=(30, 140, 150),
        split="contacts_front",
        scene="glare",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpT5e6F7g8H9j0K1l2M3",
                True,
            ),
            ("website", "https://www.example.com/tourism", False),
        ),
        slogan="把城市故事讲给更多人",
        contact_lang="zh",
        notes="背面同时放个人微信与官网两个二维码。",
    ),
    SampleCard(
        number=16,
        slug="lucas_moreau",
        layout="minimal",
        name="Lucas Moreau",
        company="Atelier Exemple SAS",
        company_en="Atelier Exemple Studio",
        department="Direction Artistique",
        title="Directeur Artistique",
        department_en="Art Direction",
        title_en="Art Director",
        contacts={
            "mobile": "+33 6 00 00 10 16",
            "landline": "+33 1 00 00 10 16",
            "email": "lucas.moreau@example.com",
            "website": "www.example.com/atelier",
            "address": "16 Rue de l'Exemple, 69002 Lyon",
        },
        mark="AE",
        accent=(60, 80, 160),
        split="even_split",
        scene="scan",
        qrs=(("website", "https://www.example.com/atelier", False),),
        slogan="La forme au service du sens.",
        contact_lang="fr",
        notes="法语职位与地址，二维码在背面。",
    ),
    SampleCard(
        number=17,
        slug="gao_zixuan",
        layout="classic",
        name="高子轩",
        company="青岛示例海洋科技有限公司",
        company_en="QINGDAO EXAMPLE MARINE TECH CO., LTD.",
        department="财务部",
        title="财务经理",
        department_en="Finance",
        title_en="Finance Manager",
        contacts={
            "mobile": "138 0013 8017",
            "landline": "0532-0000 1017",
            "fax": "0532-0000 1018",
            "email": "gao.zixuan@example.com",
            "website": "www.example.com/marine",
            "wechat": "qd_gaozx",
            "address": "青岛市崂山区示例路 17 号海洋科技园 3 号楼",
        },
        mark="青",
        accent=(16, 88, 128),
        split="identity_front",
        scene="desk_gray",
        qrs=(("website", "https://www.example.com/marine", False),),
        slogan="向海图强，向新而行",
        contact_lang="zh",
        notes="经典左侧色条版式，适合作为基线样例。",
    ),
    SampleCard(
        number=18,
        slug="priya_nair",
        layout="top_band",
        name="Priya Nair",
        company="Example Cloud Systems India Pvt. Ltd.",
        department="Engineering",
        title="Engineering Manager",
        contacts={
            "mobile": "+91 80 0000 1018",
            "landline": "+91 80 0000 1019",
            "email": "priya.nair@example.com",
            "website": "www.example.com/india-cloud",
            "address": "18 Example Tech Park, Bengaluru 560001",
        },
        mark="PN",
        accent=(222, 110, 40),
        split="even_split",
        scene="scan",
        qrs=(("website", "https://www.example.com/india-cloud", False),),
        slogan="Reliable systems, human scale.",
        contact_lang="en",
        notes="英文名片，地址只在正面，官网只在背面。",
    ),
    SampleCard(
        number=19,
        slug="ma_jiayi",
        layout="diagonal",
        name="马嘉怡",
        company="长沙示例文化传媒有限公司",
        company_en="CHANGSHA EXAMPLE CULTURE MEDIA CO., LTD.",
        department="内容部",
        title="主编",
        department_en="Content",
        title_en="Editor-in-Chief",
        contacts={
            "mobile": "138 0013 8019",
            "landline": "0731-0000 1019",
            "email": "ma.jiayi@example.com",
            "website": "www.example.com/media",
            "wechat": "cs_majiayi",
            "address": "长沙市岳麓区示例路 19 号传媒大厦 9 楼",
        },
        mark="湘",
        accent=(194, 50, 90),
        split="brand_front",
        scene="desk_warm",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpU6f7G8h9J0k1L2m3N4",
                True,
            ),
        ),
        slogan="内容有温度，传播有力量",
        contact_lang="zh",
        notes="正面只展示姓名与品牌，背面放联系方式和微信二维码。",
    ),
    SampleCard(
        number=20,
        slug="ahmed_hassan",
        layout="dark",
        name="Ahmed Hassan",
        company="Example Logistics FZE",
        department="Operations",
        title="Operations Supervisor",
        contacts={
            "mobile": "+971 50 000 1020",
            "landline": "+971 4 000 1020",
            "email": "ahmed.hassan@example.com",
            "website": "www.example.com/logistics",
            "address": "Plot 20, Example Free Zone, Dubai, UAE",
        },
        mark="EH",
        accent=(200, 160, 70),
        split="qr_front",
        scene="fabric_blue",
        qrs=(("website", "https://www.example.com/logistics", False),),
        slogan="Moving goods, keeping promises.",
        contact_lang="en",
        notes="正面放官网二维码，背面集中全部文本信息。",
    ),
    SampleCard(
        number=21,
        slug="zhou_yi",
        layout="stamp",
        name="周一",
        company="拾光示例咨询有限公司",
        company_en="SHIGUANG EXAMPLE CONSULTING CO., LTD.",
        department="咨询部",
        title="首席顾问",
        department_en="Advisory",
        title_en="Principal Advisor",
        contacts={
            "mobile": "138 0013 8021",
            "landline": "010-0000 1021",
            "email": "zhouyi@example.com",
            "website": "www.example.com/shiguang",
            "wechat": "shiguang_zy",
            "address": "北京市海淀区示例路 21 号咨询中心 5 层",
        },
        mark="拾",
        accent=(120, 42, 50),
        split="name_only_front",
        scene="desk_warm",
        qrs=(("website", "https://www.example.com/shiguang", False),),
        slogan="把复杂问题讲清楚",
        contact_lang="zh",
        notes="姓名「周一」是星期词，容易被误判成日期或问候语。",
    ),
    SampleCard(
        number=22,
        slug="xia_tian",
        layout="minimal",
        name="夏天",
        company="北京示例文化传播有限公司",
        company_en="BEIJING EXAMPLE CULTURE COMMUNICATION CO., LTD.",
        department="策划部",
        title="创意总监",
        department_en="Planning",
        title_en="Creative Director",
        contacts={
            "mobile": "138 0013 8022",
            "landline": "010-0000 1022",
            "email": "xiatian@example.com",
            "website": "www.example.com/ideas",
            "wechat": "summer_xiatian",
            "address": "北京市东城区示例路 22 号文化胡同 8 号院",
        },
        mark="夏",
        accent=(230, 140, 40),
        split="contacts_front",
        scene="scan",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpV7g8H9j0K1l2M3n4O5",
                True,
            ),
        ),
        slogan="好创意，值得被看见",
        contact_lang="zh",
        notes="姓名「夏天」是季节词，容易被当成公司名或标语。",
    ),
    SampleCard(
        number=23,
        slug="ouyang_yiyi",
        layout="classic",
        name="欧阳一一",
        company="上海示例数字科技有限公司",
        company_en="SHANGHAI EXAMPLE DIGITAL TECH CO., LTD.",
        department="技术部",
        title="架构师",
        department_en="Technology",
        title_en="Architect",
        contacts={
            "mobile": "138 0013 8023",
            "landline": "021-0000 1023",
            "email": "ouyang.yiyi@example.com",
            "website": "www.example.com/digital",
            "wechat": "sh_oyyy",
            "address": "上海市浦东新区示例路 23 号数字港 11 层",
        },
        mark="欧",
        accent=(40, 70, 140),
        split="even_split",
        scene="scan",
        qrs=(
            (
                "enterprise",
                "https://work.weixin.qq.com/ca/ca1000000000000000000023",
                False,
            ),
        ),
        slogan="把架构想清楚，再写第一行代码",
        contact_lang="zh",
        notes="复姓「欧阳」加叠字名「一一」，考验姓名切分。",
    ),
    SampleCard(
        number=24,
        slug="li_di",
        layout="top_band",
        name="李頔",
        company="北京示例科技有限公司",
        company_en="BEIJING EXAMPLE TECHNOLOGY CO., LTD.",
        department="研发部",
        title="高级工程师",
        department_en="R&D",
        title_en="Senior Engineer",
        contacts={
            "mobile": "138 0013 8024",
            "landline": "010-0000 1024",
            "email": "li.di@example.com",
            "website": "www.example.com/beijing-tech",
            "wechat": "li_di_rare",
            "address": "北京市朝阳区示例路 24 号科技楼 7 层",
        },
        mark="李",
        accent=(80, 110, 60),
        split="identity_front",
        scene="desk_warm",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpW8h9J0k1L2m3N4o5P6",
                True,
            ),
        ),
        slogan="技术让生活更简单",
        contact_lang="zh",
        notes="姓名含生僻字「頔」，考验字体渲染与 OCR 覆盖。",
    ),
    SampleCard(
        number=25,
        slug="jose_maria_oconnor",
        layout="duo",
        name="José-María O'Connor",
        company="Example Iberia Films S.L.",
        company_en="Example Iberia Films",
        department="Dirección de Fotografía",
        title="Director of Photography",
        department_en="Cinematography",
        title_en="Director of Photography",
        contacts={
            "mobile": "+34 600 000 125",
            "landline": "+34 910 000 125",
            "email": "jose.maria@example.com",
            "website": "www.example.com/iberia-films",
            "address": "Calle Ejemplo 25, 28002 Madrid",
        },
        mark="EI",
        accent=(40, 90, 100),
        split="bilingual",
        scene="fabric_blue",
        qrs=(("website", "https://www.example.com/iberia-films", False),),
        slogan="Cada fotograma cuenta.",
        slogan_en="Every frame tells the truth.",
        contact_lang="es",
        notes="姓名含重音、连字符与撇号，考验拉丁字符归一化。",
    ),
    SampleCard(
        number=26,
        slug="li_alice",
        layout="diagonal",
        name="李 Alice",
        name_en="Alice Li",
        company="深圳示例跨境工作室",
        company_en="SHENZHEN EXAMPLE CROSS-BORDER STUDIO",
        department="跨境业务部",
        title="跨境业务负责人",
        department_en="Cross-border Business",
        title_en="Cross-border Lead",
        contacts={
            "mobile": "138 0013 8026",
            "landline": "0755-0000 1026",
            "email": "li.alice@example.com",
            "website": "www.example.com/crossborder",
            "wechat": "alice_li_sz",
            "address": "深圳市福田区示例路 26 号跨境中心 9 楼",
        },
        mark="LA",
        accent=(30, 130, 120),
        split="bilingual",
        scene="desk_gray",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpX9j0K1l2M3n4O5p6Q7",
                True,
            ),
        ),
        slogan="让跨境生意更简单",
        slogan_en="Cross-border, made clear.",
        contact_lang="zh",
        notes="中英混排姓名「李 Alice」，正面中文、背面英文。",
    ),
    SampleCard(
        number=27,
        slug="sato_kenta",
        layout="vertical",
        name="佐藤 健太",
        name_en="Kenta Sato",
        company="株式会社サンプル製作所",
        company_en="SAMPLE WORKS CO., LTD.",
        department="開発部",
        title="エンジニア",
        department_en="Development",
        title_en="Engineer",
        contacts={
            "mobile": "090-0000-1027",
            "landline": "03-0000-1027",
            "email": "sato.kenta@example.com",
            "website": "www.example.com/sample-works",
            "address": "東京都品川区サンプル 4-5-6 サンプル棟 3F",
        },
        mark="佐",
        accent=(60, 90, 120),
        split="identity_front",
        scene="scan",
        qrs=(("website", "https://www.example.com/sample-works", False),),
        slogan="ものづくりに、誠実を。",
        contact_lang="ja",
        expected_name="佐藤 健太",
        notes="日文汉字与假名混排，并使用竖版名片版式。",
    ),
    SampleCard(
        number=28,
        slug="kim_minjun",
        layout="minimal",
        name="김민준",
        name_en="Minjun Kim",
        company="예시전자 주식회사",
        company_en="Example Electronics Co., Ltd.",
        department="연구개발팀",
        title="선임연구원",
        department_en="R&D Team",
        title_en="Senior Researcher",
        contacts={
            "mobile": "010-0000-1028",
            "landline": "02-0000-1028",
            "email": "kim.minjun@example.com",
            "website": "www.example.com/example-electronics",
            "address": "서울특별시 강남구 예시로 28, 예시빌딩 6층",
        },
        mark="예",
        accent=(50, 80, 150),
        split="qr_front",
        scene="desk_gray",
        qrs=(
            ("website", "https://www.example.com/example-electronics", False),
        ),
        slogan="더 나은 내일을 만듭니다.",
        contact_lang="ko",
        notes="韩文姓名与地址，用来观察 OCR 对非中英文字符的边界。",
    ),
    SampleCard(
        number=29,
        slug="a_lan",
        layout="stamp",
        name="阿岚",
        company="",
        department="",
        title="独立摄影师",
        title_en="Independent Photographer",
        contacts={
            "mobile": "138 0013 8029",
            "email": "alan.photo@example.com",
            "website": "www.example.com/alan-photo",
            "wechat": "alan_lens",
        },
        mark="岚",
        accent=(90, 74, 60),
        split={
            "front": {
                "identity": "name_role",
                "contacts": ["mobile"],
                "qrs": [],
                "slogan": True,
            },
            "back": {
                "identity": "brand",
                "contacts": ["email", "website", "wechat"],
                "qrs": [0, 1],
                "slogan": True,
            },
        },
        scene="desk_warm",
        qrs=(
            (
                "personal",
                "https://u.wechat.com/ExMpY0k1L2m3N4o5P6q7R8",
                True,
            ),
            ("website", "https://www.example.com/alan-photo", False),
        ),
        slogan="把光留在每一帧里",
        contact_lang="zh",
        notes="自由职业者：没有公司、部门和地址，名字是昵称「阿岚」。",
    ),
    SampleCard(
        number=30,
        slug="murong_yunshu",
        layout="dark",
        name="慕容 云舒",
        name_en="Yunshu Murong",
        company="上海自由贸易试验区示例国际供应链管理（集团）有限公司",
        company_en=(
            "SHANGHAI FTZ EXAMPLE INTERNATIONAL SUPPLY CHAIN "
            "MANAGEMENT (GROUP) CO., LTD."
        ),
        department="全球战略合作部",
        title="全球战略合作与渠道发展高级总监",
        department_en="Global Partnerships",
        title_en="Senior Director, Global Partnerships & Channel Development",
        contacts={
            "mobile": "+86 138 0013 8030",
            "landline": "(021) 0000 1030",
            "fax": "(021) 0000 1031",
            "email": "murong.yunshu@example.com",
            "website": "www.example.com/supply-chain",
            "wechat": "murong_ys",
            "address": (
                "上海市浦东新区自由贸易试验区示例路 30 号"
                "国际供应链中心 A 座 28 层"
            ),
        },
        mark="慕",
        accent=(150, 110, 45),
        split="contacts_front",
        scene="fabric_blue",
        qrs=(
            (
                "enterprise",
                "https://work.weixin.qq.com/ca/ca1000000000000000000030",
                False,
            ),
            (
                "personal",
                "https://u.wechat.com/ExMpZ1l2M3n4O5p6Q7r8S9",
                True,
            ),
        ),
        slogan="链接全球，稳达每一程",
        contact_lang="zh",
        notes="超长公司名、括号、超长职位与复姓，考验长文本缩放。",
    ),
]


def _mix(
    first: tuple[int, int, int], second: tuple[int, int, int], amount: float
) -> tuple[int, int, int]:
    """Blend two RGB colours by `amount` toward `second`."""
    return tuple(
        round(a * (1 - amount) + b * amount)
        for a, b in zip(first, second, strict=True)
    )


def _luminance(color: tuple[int, int, int]) -> float:
    """Return perceived brightness from 0 to 1 for an RGB colour."""
    red, green, blue = color
    return (0.299 * red + 0.587 * green + 0.114 * blue) / 255.0


def _on_color(color: tuple[int, int, int]) -> tuple[int, int, int]:
    """Pick a readable foreground colour on top of `color`."""
    if _luminance(color) > 0.62:
        return (24, 24, 24)
    return (250, 248, 242)


def _script_family(text: str) -> str | None:
    """Return the font family needed for the script in `text`."""
    if re.search(r"[\uac00-\ud7af\u1100-\u11ff]", text):
        return "ko"
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\u3400-\u9fff]", text):
        return "cjk"
    return None


@lru_cache(maxsize=256)
def _load_font(
    family: str, size: int, bold: bool = False
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a font for one family and size with graceful fallback."""
    key = (family, bold)
    if family in {"sans", "serif", "mono"}:
        candidates = _FONT_FILES.get(key) or _FONT_FILES[(family, False)]
    else:
        candidates = _FONT_FILES.get(key) or _FONT_FILES[("cjk", False)]
    for path, index in candidates:
        if not Path(path).exists():
            continue
        try:
            if index is not None:
                return ImageFont.truetype(path, size, index=index)
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return cf._font(size, bold=bold)


def _font_for(
    text: str, size: int, family: str = "sans", bold: bool = False
) -> Any:
    """Choose a font that covers the script of `text`."""
    script = _script_family(text)
    if script is None:
        return _load_font(family, size, bold)
    if family in {"serif", "song"} and script == "cjk":
        return _load_font("song", size, bold)
    if script in {"ja", "ko"}:
        return _load_font(script, size, bold)
    if family in {"serif", "song"}:
        return _load_font("song" if family == "song" else "cjk", size, bold)
    return _load_font("cjk", size, bold)


def _fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: float,
    size: int,
    family: str = "sans",
    bold: bool = False,
    min_size: int = 10,
) -> tuple[Any, int]:
    """Shrink a font until `text` fits within `max_width`."""
    size = max(min_size, size)
    while size > min_size:
        font = _font_for(text, size, family, bold)
        if draw.textlength(text, font=font) <= max_width:
            return font, size
        size -= 1
    return _font_for(text, min_size, family, bold), min_size


def _draw_fit(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    max_width: float,
    size: int,
    fill: tuple[int, int, int],
    family: str = "sans",
    bold: bool = False,
    min_size: int = 10,
    anchor: str = "la",
) -> int:
    """Draw text scaled to fit one line and return the used size."""
    font, used = _fit_font(draw, text, max_width, size, family, bold, min_size)
    draw.text(xy, text, font=font, fill=fill, anchor=anchor)
    return used


def _wrap_text(
    draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: float
) -> list[str]:
    """Wrap mixed text into lines that fit within `max_width`."""
    units = list(text) if _script_family(text) else re.findall(r"\S+\s*", text)
    lines: list[str] = []
    current = ""
    for unit in units:
        candidate = current + unit
        if not current or draw.textlength(candidate, font=font) <= max_width:
            current = candidate
        else:
            lines.append(current.rstrip())
            current = unit
    if current.strip():
        lines.append(current.rstrip())
    return lines or [text]


def _draw_wrapped(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    max_width: float,
    size: int,
    fill: tuple[int, int, int],
    family: str = "sans",
    bold: bool = False,
    max_lines: int = 3,
    line_height: int = 0,
    min_size: int = 9,
    anchor: str = "la",
) -> float:
    """Draw wrapped text within `max_lines` and return the next y."""
    if not text:
        return xy[1]
    chosen = _font_for(text, size, family, bold)
    lines = _wrap_text(draw, text, chosen, max_width)
    used = size
    while len(lines) > max_lines and used > min_size:
        used -= 1
        chosen = _font_for(text, used, family, bold)
        lines = _wrap_text(draw, text, chosen, max_width)
    while (
        len(lines) > 1
        and used > min_size
        and len(lines[-1]) < len(lines[0]) * 0.32
    ):
        used -= 1
        chosen = _font_for(text, used, family, bold)
        lines = _wrap_text(draw, text, chosen, max_width)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][:-1] + "…" if len(lines[-1]) > 1 else "…"
    step = line_height or round(used * 1.28)
    y = xy[1]
    for line in lines:
        _draw_fit(
            draw,
            (xy[0], y),
            line,
            max_width,
            used,
            fill,
            family,
            bold,
            min_size=min_size,
            anchor=anchor,
        )
        y += step
    return y


def _draw_mark(
    draw: ImageDraw.ImageDraw,
    box: tuple[float, float, float],
    mark: str,
    fill: tuple[int, int, int],
    ink: tuple[int, int, int],
    shape: str = "rounded",
) -> None:
    """Draw a rounded square or circular monogram mark."""
    x0, y0, x1, y1 = box
    side = x1 - x0
    if shape == "circle":
        draw.ellipse([x0, y0, x1, y1], fill=fill)
    else:
        draw.rounded_rectangle(
            [x0, y0, x1, y1], radius=max(8, int(side * 0.22)), fill=fill
        )
    size = int(side * 0.5)
    while size > 12:
        font = _font_for(mark, size, bold=True)
        if draw.textlength(mark, font=font) <= side * 0.72:
            break
        size -= 1
    font = _font_for(mark, size, bold=True)
    draw.text(
        ((x0 + x1) / 2, (y0 + y1) / 2), mark, font=font, fill=ink, anchor="mm"
    )


def _draw_lines(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    lines: list[str],
    max_width: float,
    size: int,
    fill: tuple[int, int, int],
    gap: float,
    family: str = "sans",
    bold: bool = False,
    centered: bool = False,
    cx: float = 0.0,
) -> float:
    """Draw contact lines and return the y position after the last line."""
    for line in lines:
        if centered:
            _draw_fit(
                draw,
                (cx, y),
                line,
                max_width,
                size,
                fill,
                family,
                bold,
                min_size=10,
                anchor="ma",
            )
        else:
            _draw_fit(
                draw,
                (x, y),
                line,
                max_width,
                size,
                fill,
                family,
                bold,
                min_size=10,
            )
        y += gap
    return y


def _contact_line(key: str, value: str, lang: str) -> str:
    """Format one contact value with a language-specific label."""
    if lang == "plain":
        return value
    labels = CONTACT_LABELS.get(lang, CONTACT_LABELS["zh"])
    label = labels.get(key, key)
    separator = "：" if lang in {"zh", "ja"} else ": "
    return f"{label}{separator}{value}"


def _qr_caption(kind: str, lang: str) -> str:
    """Return a short caption below a QR tile."""
    table = QR_LABELS.get(lang, QR_LABELS["zh"])
    return table.get(kind, "")


def _palette(spec: SampleCard) -> dict[str, tuple[int, int, int]]:
    """Build the colour palette for one card layout."""
    accent = spec.accent
    on_accent = _on_color(accent)
    if spec.layout == "dark":
        ink = (242, 238, 228)
        muted = (174, 168, 156)
        return {
            "bg": (24, 26, 32),
            "ink": ink,
            "muted": muted,
            "subtle": (62, 64, 74),
            "accent": accent,
            "accent_soft": _mix(accent, (255, 255, 255), 0.18),
            "on_accent": on_accent,
        }
    if spec.layout == "stamp":
        bg = (246, 240, 228)
        return {
            "bg": bg,
            "ink": (34, 30, 26),
            "muted": (130, 118, 102),
            "subtle": _mix(accent, bg, 0.72),
            "accent": accent,
            "accent_soft": _mix(accent, bg, 0.82),
            "on_accent": on_accent,
        }
    if spec.layout == "top_band":
        bg = (250, 248, 244)
    elif spec.layout in {"minimal", "vertical"}:
        bg = (252, 250, 245)
    elif spec.layout == "duo":
        bg = (255, 255, 255)
    else:
        bg = (255, 255, 255)
    return {
        "bg": bg,
        "ink": (28, 28, 28),
        "muted": (118, 118, 118),
        "subtle": (228, 226, 222),
        "accent": accent,
        "accent_soft": _mix(accent, bg, 0.82),
        "on_accent": on_accent,
    }


def _present_contacts(spec: SampleCard) -> list[str]:
    """Return contact keys present on the card in display order."""
    return [key for key in CONTACT_ORDER if spec.contacts.get(key)]


def _resolve_split(
    spec: SampleCard,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Resolve the front and back content plan for one card."""
    present = _present_contacts(spec)
    qr_count = len(spec.qrs)
    if isinstance(spec.split, dict):
        front = {
            "lang": None,
            "qrs": [],
            "slogan": False,
            **spec.split["front"],
        }
        back = {"lang": None, "qrs": [], "slogan": False, **spec.split["back"]}
        return front, back

    if spec.split == "bilingual":
        mid = max(1, len(present) // 2)
        if mid >= len(present):
            mid = max(0, len(present) - 1)
        return (
            {
                "identity": "primary",
                "contacts": present[:mid],
                "qrs": [],
                "slogan": False,
                "lang": None,
            },
            {
                "identity": "en",
                "contacts": present[mid:],
                "qrs": list(range(qr_count)),
                "slogan": True,
                "lang": "en",
            },
        )
    if spec.split == "brand_front":
        return (
            {
                "identity": "full",
                "contacts": [],
                "qrs": [],
                "slogan": True,
                "lang": None,
            },
            {
                "identity": "compact",
                "contacts": present,
                "qrs": list(range(qr_count)),
                "slogan": False,
                "lang": None,
            },
        )
    if spec.split == "contacts_front":
        front_keys = [key for key in present if key != "address"]
        if not front_keys:
            front_keys = present
        back_keys = [key for key in present if key not in front_keys]
        return (
            {
                "identity": "full",
                "contacts": front_keys,
                "qrs": [],
                "slogan": False,
                "lang": None,
            },
            {
                "identity": "compact",
                "contacts": back_keys,
                "qrs": list(range(qr_count)),
                "slogan": True,
                "lang": None,
            },
        )
    if spec.split == "even_split":
        return (
            {
                "identity": "full",
                "contacts": present[::2],
                "qrs": list(range(qr_count // 2)),
                "slogan": False,
                "lang": None,
            },
            {
                "identity": "compact",
                "contacts": present[1::2],
                "qrs": list(range(qr_count // 2, qr_count)),
                "slogan": True,
                "lang": None,
            },
        )
    if spec.split == "qr_front":
        return (
            {
                "identity": "full",
                "contacts": [],
                "qrs": list(range(qr_count)),
                "slogan": True,
                "lang": None,
            },
            {
                "identity": "compact",
                "contacts": present,
                "qrs": [],
                "slogan": False,
                "lang": None,
            },
        )
    if spec.split == "name_only_front":
        return (
            {
                "identity": "name_role",
                "contacts": [],
                "qrs": [],
                "slogan": True,
                "lang": None,
            },
            {
                "identity": "brand",
                "contacts": present,
                "qrs": list(range(qr_count)),
                "slogan": False,
                "lang": None,
            },
        )
    return (
        {
            "identity": "full",
            "contacts": present[:2],
            "qrs": [],
            "slogan": False,
            "lang": None,
        },
        {
            "identity": "compact",
            "contacts": present[2:],
            "qrs": list(range(qr_count)),
            "slogan": True,
            "lang": None,
        },
    )


def _role(department: str, title: str) -> str:
    """Join a department and title with the card separator."""
    return " · ".join(part for part in (department, title) if part)


def _slogan_for(spec: SampleCard, identity: str) -> str:
    """Pick the slogan variant matching an identity language."""
    if identity == "en":
        return spec.slogan_en or spec.slogan
    return spec.slogan


def _build_face(
    spec: SampleCard, side: str, conf: dict[str, Any]
) -> dict[str, Any]:
    """Build the drawable content for one card side."""
    identity = conf.get("identity", "full")
    name = ""
    company = ""
    company_sub = ""
    role = ""
    if identity == "full":
        name = spec.name
        company = spec.company
        company_sub = spec.company_en
        role = _role(spec.department, spec.title)
    elif identity == "primary":
        name = spec.name
        company = spec.company
        role = _role(spec.department, spec.title)
    elif identity == "en":
        name = spec.name_en or spec.name
        company = spec.company_en or spec.company
        role = _role(
            spec.department_en or spec.department,
            spec.title_en or spec.title,
        )
    elif identity == "name_role":
        name = spec.name
        role = _role(spec.department, spec.title)
    elif identity == "compact":
        company = spec.company or spec.company_en
        company_sub = spec.company_en if spec.company else ""
        role = ""
    elif identity == "brand":
        company = spec.company
        company_sub = spec.company_en
    if company_sub.strip().lower() == company.strip().lower():
        company_sub = ""
    lang = conf.get("lang") or spec.contact_lang
    keys = [key for key in conf.get("contacts", []) if spec.contacts.get(key)]
    lines = [_contact_line(key, spec.contacts[key], lang) for key in keys]
    qrs = []
    for index in conf.get("qrs", []):
        kind, payload, logo = spec.qrs[index]
        qrs.append({"kind": kind, "data": payload, "logo": logo})
    return {
        "side": side,
        "mark": spec.mark,
        "name": name,
        "company": company,
        "company_sub": company_sub,
        "role": role,
        "lines": lines,
        "qrs": qrs,
        "slogan": _slogan_for(spec, identity) if conf.get("slogan") else "",
        "lang": lang,
        "identity": identity,
    }


def _draw_qrs(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    qrs: list[dict[str, Any]],
    x: float,
    y: float,
    px: int,
    direction: str = "vertical",
    gap: int = 14,
    caption: bool = False,
    lang: str = "zh",
) -> None:
    """Paste QR tiles with a subtle border and optional caption."""
    for index, qr in enumerate(qrs):
        tile = cf.make_qr(str(qr["data"]), px, logo=bool(qr["logo"]))
        if direction == "horizontal":
            tx = x + index * (px + gap)
            ty = y
        else:
            tx = x
            ty = y + index * (px + gap + (18 if caption else 0))
        canvas.paste(tile, (int(tx), int(ty)))
        draw.rectangle(
            [tx - 1, ty - 1, tx + px, ty + px],
            outline=(210, 210, 210),
            width=2,
        )
        if caption:
            label = _qr_caption(str(qr["kind"]), lang)
            if label:
                _draw_fit(
                    draw,
                    (tx + px / 2, ty + px + 4),
                    label,
                    px,
                    12,
                    (118, 118, 118),
                    anchor="ma",
                )


def _qr_block_size(qrs: list[dict[str, Any]], single: int, double: int) -> int:
    """Pick a QR pixel size for one or two codes."""
    return single if len(qrs) <= 1 else double


def _layout_classic(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    face: dict[str, Any],
    palette: dict[str, tuple[int, int, int]],
    width: int,
    height: int,
) -> None:
    """Draw the classic left accent bar layout."""
    accent = palette["accent"]
    ink = palette["ink"]
    muted = palette["muted"]
    draw.rectangle([0, 0, width - 1, height - 1], fill=palette["bg"])
    draw.rectangle([0, 0, 14, height], fill=accent)
    _draw_mark(
        draw, (56, 50, 134, 128), face["mark"], accent, palette["on_accent"]
    )
    if face["company"]:
        _draw_fit(
            draw,
            (156, 56),
            face["company"],
            width - 156 - 64,
            32,
            ink,
            bold=True,
            min_size=16,
        )
    if face["company_sub"]:
        _draw_fit(
            draw,
            (158, 102),
            face["company_sub"],
            width - 158 - 64,
            13,
            muted,
            min_size=9,
        )
    draw.line([56, 160, width - 56, 160], fill=palette["subtle"], width=2)

    qrs = face["qrs"]
    qr_px = _qr_block_size(qrs, 164, 126)
    qr_gap = 14
    qr_col = qr_px if qrs else 0
    right = width - 56 - (qr_col + 24 if qrs else 0)
    y = 192
    if face["name"]:
        _draw_fit(
            draw,
            (56, 190),
            face["name"],
            right - 56,
            54,
            ink,
            bold=True,
            min_size=22,
        )
        y = 258
    if face["role"]:
        _draw_fit(
            draw,
            (58, y),
            face["role"],
            right - 58,
            23,
            accent,
            bold=True,
            min_size=12,
        )
        y += 56
    lines = face["lines"]
    if lines:
        start = max(y, 214) if not face["name"] else y
        if not face["name"]:
            start = 214
        if face["name"] and not face["role"]:
            start = 270
        avail = height - start - 62
        gap = min(30, avail / max(1, len(lines)))
        size = max(13, min(19, int(gap * 0.66)))
        end = _draw_lines(
            draw,
            58,
            start,
            lines,
            right - 58,
            size,
            (58, 58, 58) if face["side"] == "front" else ink,
            gap,
        )
    else:
        end = start
    if face["slogan"] and (not lines or end < height - 50):
        _draw_fit(
            draw,
            (58, height - 54),
            face["slogan"],
            right - 58,
            16,
            accent,
            min_size=10,
        )
    if qrs:
        qr_y = 196
        _draw_qrs(
            canvas, draw, qrs, width - 56 - qr_px, qr_y, qr_px, gap=qr_gap
        )


def _layout_top_band(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    face: dict[str, Any],
    palette: dict[str, tuple[int, int, int]],
    width: int,
    height: int,
) -> None:
    """Draw a coloured header band with a body below."""
    accent = palette["accent"]
    on_accent = palette["on_accent"]
    ink = palette["ink"]
    band = 204
    draw.rectangle([0, 0, width - 1, height - 1], fill=palette["bg"])
    draw.rectangle([0, 0, width, band], fill=accent)
    _draw_mark(draw, (56, 36, 128, 108), face["mark"], on_accent, accent)
    if face["company"]:
        _draw_fit(
            draw,
            (148, 42),
            face["company"],
            width - 148 - 56,
            30,
            on_accent,
            bold=True,
            min_size=15,
        )
    if face["company_sub"]:
        _draw_fit(
            draw,
            (150, 88),
            face["company_sub"],
            width - 150 - 56,
            13,
            _mix(on_accent, accent, 0.24),
            min_size=9,
        )
    if face["name"]:
        _draw_fit(
            draw,
            (56, 116),
            face["name"],
            width - 112,
            46,
            on_accent,
            bold=True,
            min_size=20,
        )
        if face["role"]:
            _draw_fit(
                draw,
                (58, 170),
                face["role"],
                width - 116,
                20,
                _mix(on_accent, accent, 0.12),
                min_size=10,
            )
    elif face["slogan"]:
        _draw_fit(
            draw,
            (56, 126),
            face["slogan"],
            width - 112,
            28,
            on_accent,
            bold=True,
            min_size=13,
        )

    qrs = face["qrs"]
    qr_px = _qr_block_size(qrs, 158, 112)
    if qrs:
        _draw_qrs(
            canvas,
            draw,
            qrs,
            width - 56 - qr_px,
            236,
            qr_px,
            gap=12,
        )
    lines = face["lines"]
    right_limit = width - 56 - (qr_px + 22 if qrs else 0)
    body_top = 234
    end = body_top
    if lines:
        if not qrs and len(lines) >= 4:
            col_gap = 34
            col_w = (right_limit - 56 - col_gap) / 2
            split = math.ceil(len(lines) / 2)
            for index, group in enumerate((lines[:split], lines[split:])):
                x = 56 + index * (col_w + col_gap)
                if group:
                    gap = min(32, (height - body_top - 40) / len(group))
                    _draw_lines(
                        draw,
                        x,
                        body_top,
                        group,
                        col_w,
                        18,
                        ink,
                        gap,
                    )
            end = body_top + 32 * max(len(lines[:split]), len(lines[split:]))
        else:
            gap = min(31, (height - body_top - 44) / max(1, len(lines)))
            size = max(13, min(18, int(gap * 0.64)))
            end = _draw_lines(
                draw,
                58,
                body_top,
                lines,
                right_limit - 58,
                size,
                ink,
                gap,
            )
    if face["slogan"] and face["name"] and (not lines or end < height - 48):
        _draw_fit(
            draw,
            (58, height - 52),
            face["slogan"],
            right_limit - 58,
            16,
            accent,
            bold=True,
            min_size=10,
        )


def _layout_minimal(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    face: dict[str, Any],
    palette: dict[str, tuple[int, int, int]],
    width: int,
    height: int,
) -> None:
    """Draw a centred, whitespace-heavy minimal layout."""
    accent = palette["accent"]
    ink = palette["ink"]
    muted = palette["muted"]
    draw.rectangle([0, 0, width - 1, height - 1], fill=palette["bg"])
    qrs = face["qrs"]
    qr_px = _qr_block_size(qrs, 150, 112)
    qr_col = qr_px + 28 if qrs else 0
    left = 56
    right = width - 56 - qr_col
    cx = (left + right) / 2
    content_w = right - left

    if face["name"]:
        if face["company"]:
            _draw_fit(
                draw,
                (cx, 50),
                face["company"],
                content_w,
                21,
                ink,
                bold=True,
                min_size=12,
                anchor="ma",
            )
        if face["company_sub"]:
            _draw_fit(
                draw,
                (cx, 82),
                face["company_sub"],
                content_w,
                12,
                muted,
                min_size=8,
                anchor="ma",
            )
        draw.line([cx - 22, 112, cx + 22, 112], fill=accent, width=3)
        _draw_fit(
            draw,
            (cx, 134),
            face["name"],
            content_w,
            52,
            ink,
            bold=True,
            min_size=22,
            anchor="ma",
        )
        lines_y = 296
        if face["role"]:
            _draw_fit(
                draw,
                (cx, 204),
                face["role"],
                content_w,
                20,
                accent,
                min_size=10,
                anchor="ma",
            )
    else:
        mark_side = 86
        _draw_mark(
            draw,
            (cx - mark_side / 2, 58, cx + mark_side / 2, 58 + mark_side),
            face["mark"],
            accent,
            palette["on_accent"],
            shape="circle",
        )
        if face["company"]:
            _draw_fit(
                draw,
                (cx, 162),
                face["company"],
                content_w,
                26,
                ink,
                bold=True,
                min_size=13,
                anchor="ma",
            )
        if face["company_sub"]:
            _draw_fit(
                draw,
                (cx, 200),
                face["company_sub"],
                content_w,
                12,
                muted,
                min_size=8,
                anchor="ma",
            )
        lines_y = 262

    lines = face["lines"]
    end = lines_y
    if lines:
        avail = height - lines_y - 46
        gap = min(30, avail / max(1, len(lines)))
        size = max(12, min(17, int(gap * 0.64)))
        end = _draw_lines(
            draw,
            left,
            lines_y,
            lines,
            content_w,
            size,
            ink,
            gap,
            centered=True,
            cx=cx,
        )
    if face["slogan"] and (not lines or end < height - 44):
        _draw_fit(
            draw,
            (cx, max(min(end + 12, height - 52), height - 52)),
            face["slogan"],
            content_w,
            15,
            accent,
            min_size=9,
            anchor="ma",
        )
    if qrs:
        _draw_qrs(
            canvas,
            draw,
            qrs,
            width - 56 - qr_px,
            height - 56 - qr_px,
            qr_px,
            gap=10,
        )


def _layout_dark(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    face: dict[str, Any],
    palette: dict[str, tuple[int, int, int]],
    width: int,
    height: int,
) -> None:
    """Draw a dark card with an accent edge and soft accents."""
    accent = palette["accent"]
    ink = palette["ink"]
    muted = palette["muted"]
    bg = palette["bg"]
    accent_soft = palette["accent_soft"]
    draw.rectangle([0, 0, width - 1, height - 1], fill=bg)
    draw.polygon(
        [
            (width * 0.58, 0),
            (width, 0),
            (width, height),
            (width * 0.78, height),
        ],
        fill=_mix(bg, accent, 0.07),
    )
    draw.rectangle([0, 0, 8, height], fill=accent)
    _draw_mark(
        draw,
        (54, 46, 126, 118),
        face["mark"],
        accent,
        palette["on_accent"],
    )
    if face["company"]:
        _draw_fit(
            draw,
            (148, 50),
            face["company"],
            width - 148 - 60,
            30,
            ink,
            bold=True,
            min_size=14,
        )
    if face["company_sub"]:
        _draw_fit(
            draw,
            (150, 94),
            face["company_sub"],
            width - 150 - 60,
            13,
            muted,
            min_size=9,
        )
    draw.line([56, 152, width - 56, 152], fill=palette["subtle"], width=1)
    qrs = face["qrs"]
    qr_px = _qr_block_size(qrs, 164, 126)
    qr_col = qr_px + 24 if qrs else 0
    right = width - 56 - qr_col
    if face["name"]:
        _draw_fit(
            draw,
            (56, 180),
            face["name"],
            right - 56,
            52,
            ink,
            bold=True,
            min_size=22,
        )
        if face["role"]:
            _draw_fit(
                draw,
                (58, 248),
                face["role"],
                right - 58,
                21,
                accent_soft,
                bold=True,
                min_size=10,
            )
        lines_y = 306
    else:
        if face["slogan"]:
            _draw_fit(
                draw,
                (56, 190),
                face["slogan"],
                right - 56,
                28,
                accent_soft,
                bold=True,
                min_size=13,
            )
        lines_y = 258
    lines = face["lines"]
    end = lines_y
    if lines:
        avail = height - lines_y - 44
        gap = min(29, avail / max(1, len(lines)))
        size = max(13, min(18, int(gap * 0.64)))
        end = _draw_lines(
            draw,
            58,
            lines_y,
            lines,
            right - 58,
            size,
            ink,
            gap,
        )
    if face["slogan"] and face["name"] and (not lines or end < height - 48):
        _draw_fit(
            draw,
            (58, height - 50),
            face["slogan"],
            right - 58,
            15,
            accent_soft,
            min_size=9,
        )
    if qrs:
        _draw_qrs(
            canvas,
            draw,
            qrs,
            width - 56 - qr_px,
            192,
            qr_px,
            gap=14,
        )


def _layout_diagonal(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    face: dict[str, Any],
    palette: dict[str, tuple[int, int, int]],
    width: int,
    height: int,
) -> None:
    """Draw a slanted colour band that moves between front and back."""
    accent = palette["accent"]
    on_accent = palette["on_accent"]
    ink = palette["ink"]
    draw.rectangle([0, 0, width - 1, height - 1], fill=palette["bg"])
    if face["side"] == "front":
        draw.polygon([(0, 0), (width, 0), (width, 126), (0, 222)], fill=accent)
        _draw_mark(draw, (54, 34, 116, 96), face["mark"], on_accent, accent)
        if face["company"]:
            _draw_fit(
                draw,
                (136, 38),
                face["company"],
                width - 136 - 56,
                29,
                on_accent,
                bold=True,
                min_size=14,
            )
        if face["company_sub"]:
            _draw_fit(
                draw,
                (138, 82),
                face["company_sub"],
                width - 138 - 56,
                12,
                _mix(on_accent, accent, 0.22),
                min_size=8,
            )
        qrs = face["qrs"]
        qr_px = _qr_block_size(qrs, 156, 118)
        if qrs:
            _draw_qrs(
                canvas,
                draw,
                qrs,
                width - 56 - qr_px,
                248,
                qr_px,
                gap=12,
            )
        right = width - 56 - (qr_px + 24 if qrs else 0)
        y = 242
        if face["name"]:
            _draw_fit(
                draw,
                (56, 242),
                face["name"],
                right - 56,
                48,
                ink,
                bold=True,
                min_size=20,
            )
            y = 310
        if face["role"]:
            _draw_fit(
                draw,
                (58, y),
                face["role"],
                right - 58,
                21,
                accent,
                bold=True,
                min_size=10,
            )
            y += 52
        lines = face["lines"]
        if lines:
            start = y if face["name"] else 220
            if face["name"] and not face["role"]:
                start = 318
            avail = height - start - 44
            gap = min(29, avail / max(1, len(lines)))
            size = max(12, min(18, int(gap * 0.64)))
            end = _draw_lines(
                draw,
                58,
                start,
                lines,
                right - 58,
                size,
                ink,
                gap,
            )
        else:
            end = y
        if face["slogan"] and (not lines or end < height - 44):
            _draw_fit(
                draw,
                (58, height - 48),
                face["slogan"],
                right - 58,
                15,
                accent,
                bold=True,
                min_size=9,
            )
    else:
        draw.polygon(
            [
                (0, height),
                (width, height),
                (width, height - 132),
                (0, height - 210),
            ],
            fill=accent,
        )
        qrs = face["qrs"]
        qr_px = _qr_block_size(qrs, 154, 116)
        if qrs:
            _draw_qrs(
                canvas,
                draw,
                qrs,
                width - 56 - qr_px,
                50,
                qr_px,
                gap=12,
            )
        right = width - 56 - (qr_px + 24 if qrs else 0)
        lines_y = 58
        lines = face["lines"]
        end = lines_y
        if lines:
            avail = height - 232 - lines_y
            gap = min(31, avail / max(1, len(lines)))
            size = max(12, min(18, int(gap * 0.64)))
            end = _draw_lines(
                draw,
                58,
                lines_y,
                lines,
                right - 58,
                size,
                ink,
                gap,
            )
        if face["name"]:
            name_y = end + 8
            _draw_fit(
                draw,
                (58, name_y),
                face["name"],
                right - 58,
                30,
                ink,
                bold=True,
                min_size=14,
            )
            if face["role"]:
                _draw_fit(
                    draw,
                    (60, name_y + 40),
                    face["role"],
                    right - 60,
                    17,
                    accent,
                    bold=True,
                    min_size=10,
                )
        band_y = height - 158
        if face["company"]:
            _draw_fit(
                draw,
                (56, band_y),
                face["company"],
                width - 112,
                28,
                on_accent,
                bold=True,
                min_size=13,
            )
        if face["company_sub"]:
            _draw_fit(
                draw,
                (58, band_y + 42),
                face["company_sub"],
                width - 116,
                12,
                _mix(on_accent, accent, 0.22),
                min_size=8,
            )
        if face["slogan"]:
            _draw_fit(
                draw,
                (58, band_y + 74),
                face["slogan"],
                width - 116,
                16,
                _mix(on_accent, accent, 0.1),
                bold=True,
                min_size=9,
            )


def _layout_duo(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    face: dict[str, Any],
    palette: dict[str, tuple[int, int, int]],
    width: int,
    height: int,
) -> None:
    """Draw a two-column layout with a solid side panel."""
    accent = palette["accent"]
    on_accent = palette["on_accent"]
    ink = palette["ink"]
    panel = 300
    draw.rectangle([0, 0, width - 1, height - 1], fill=palette["bg"])
    draw.rectangle([0, 0, panel, height], fill=accent)
    _draw_mark(
        draw,
        (52, 46, 124, 118),
        face["mark"],
        on_accent,
        accent,
    )
    y = 148
    if face["company"]:
        y = _draw_wrapped(
            draw,
            (44, y),
            face["company"],
            panel - 88,
            21,
            on_accent,
            bold=True,
            max_lines=3,
            line_height=26,
            min_size=12,
        )
    if face["company_sub"]:
        y = _draw_wrapped(
            draw,
            (46, y + 4),
            face["company_sub"],
            panel - 92,
            12,
            _mix(on_accent, accent, 0.25),
            max_lines=3,
            line_height=16,
            min_size=8,
        )
    qrs = face["qrs"]
    panel_qr_y = 326
    if len(qrs) == 1:
        qr_px = 146
        _draw_qrs(
            canvas,
            draw,
            qrs,
            (panel - qr_px) / 2,
            panel_qr_y,
            qr_px,
        )
    elif qrs:
        qr_px = 108
        _draw_qrs(
            canvas,
            draw,
            qrs,
            36,
            panel_qr_y,
            qr_px,
            direction="horizontal",
            gap=12,
        )
    if face["slogan"]:
        _draw_wrapped(
            draw,
            (46, height - 66),
            face["slogan"],
            panel - 92,
            15,
            _mix(on_accent, accent, 0.12),
            bold=True,
            max_lines=2,
            line_height=20,
            min_size=9,
        )
    left = panel + 38
    right = width - 56
    if face["name"]:
        _draw_fit(
            draw,
            (left, 62),
            face["name"],
            right - left,
            44,
            ink,
            bold=True,
            min_size=20,
        )
        if face["role"]:
            _draw_fit(
                draw,
                (left + 2, 126),
                face["role"],
                right - left - 2,
                20,
                accent,
                bold=True,
                min_size=10,
            )
        lines_y = 202
    else:
        if face["slogan"]:
            _draw_fit(
                draw,
                (left, 92),
                face["slogan"],
                right - left,
                28,
                ink,
                bold=True,
                min_size=13,
            )
            lines_y = 172
        else:
            lines_y = 92
    lines = face["lines"]
    if lines:
        avail = height - lines_y - 60
        gap = min(32, avail / max(1, len(lines)))
        size = max(13, min(18, int(gap * 0.64)))
        _draw_lines(
            draw,
            left + 2,
            lines_y,
            lines,
            right - left - 2,
            size,
            ink,
            gap,
        )


def _layout_vertical(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    face: dict[str, Any],
    palette: dict[str, tuple[int, int, int]],
    width: int,
    height: int,
) -> None:
    """Draw a tall vertical card layout."""
    accent = palette["accent"]
    ink = palette["ink"]
    muted = palette["muted"]
    draw.rectangle([0, 0, width - 1, height - 1], fill=palette["bg"])
    draw.rectangle([0, 0, 14, height], fill=accent)
    _draw_mark(
        draw, (44, 44, 116, 116), face["mark"], accent, palette["on_accent"]
    )
    if face["company"]:
        _draw_fit(
            draw,
            (132, 48),
            face["company"],
            width - 132 - 44,
            24,
            ink,
            bold=True,
            min_size=12,
        )
    if face["company_sub"]:
        _draw_fit(
            draw,
            (134, 86),
            face["company_sub"],
            width - 134 - 44,
            11,
            muted,
            min_size=8,
        )
    draw.line([44, 144, width - 44, 144], fill=palette["subtle"], width=2)
    qrs = face["qrs"]
    qr_px = _qr_block_size(qrs, 170, 128)
    if qrs:
        if len(qrs) > 1:
            total = qr_px * len(qrs) + 16 * (len(qrs) - 1)
            qr_x = (width - total) / 2
            qr_y = height - 44 - qr_px
            _draw_qrs(
                canvas,
                draw,
                qrs,
                qr_x,
                qr_y,
                qr_px,
                direction="horizontal",
                gap=16,
            )
        else:
            qr_y = height - 48 - qr_px
            _draw_qrs(
                canvas,
                draw,
                qrs,
                width - 44 - qr_px,
                qr_y,
                qr_px,
            )
        qr_top = height - 48 - qr_px
    else:
        qr_top = height - 44
    if face["name"]:
        _draw_fit(
            draw,
            (44, 172),
            face["name"],
            width - 88,
            56,
            ink,
            bold=True,
            min_size=22,
        )
        if face["role"]:
            _draw_fit(
                draw,
                (46, 252),
                face["role"],
                width - 92,
                22,
                accent,
                bold=True,
                min_size=10,
            )
        lines_y = 322
    else:
        if face["slogan"]:
            _draw_fit(
                draw,
                (44, 186),
                face["slogan"],
                width - 88,
                28,
                ink,
                bold=True,
                min_size=13,
            )
        lines_y = 262
    lines = face["lines"]
    end = lines_y
    if lines:
        avail = qr_top - 20 - lines_y
        gap = min(34, max(20, avail / max(1, len(lines))))
        size = max(13, min(19, int(gap * 0.64)))
        end = _draw_lines(
            draw,
            48,
            lines_y,
            lines,
            width - 92,
            size,
            ink,
            gap,
        )
    if face["slogan"] and face["name"] and end < qr_top - 20:
        _draw_fit(
            draw,
            (48, end + 4),
            face["slogan"],
            width - 92,
            15,
            accent,
            min_size=9,
        )


def _layout_stamp(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    face: dict[str, Any],
    palette: dict[str, tuple[int, int, int]],
    width: int,
    height: int,
) -> None:
    """Draw a warm, stamp-themed layout with a watermarked monogram."""
    accent = palette["accent"]
    ink = palette["ink"]
    muted = palette["muted"]
    bg = palette["bg"]
    draw.rectangle([0, 0, width - 1, height - 1], fill=bg)
    ring_color = _mix(accent, bg, 0.88)
    draw.ellipse(
        [width - 310, -80, width + 60, 290],
        outline=ring_color,
        width=18,
    )
    draw.ellipse(
        [width - 250, -20, width - 10, 220],
        outline=ring_color,
        width=3,
    )
    watermark_font = _font_for(face["mark"], 150, family="song", bold=True)
    draw.text(
        (width - 130, 105),
        face["mark"],
        font=watermark_font,
        fill=_mix(accent, bg, 0.9),
        anchor="mm",
    )
    _draw_mark(
        draw,
        (54, 44, 132, 122),
        face["mark"],
        accent,
        palette["on_accent"],
        shape="circle",
    )
    if face["company"]:
        _draw_fit(
            draw,
            (152, 50),
            face["company"],
            width - 152 - 60,
            29,
            ink,
            bold=True,
            min_size=14,
        )
    if face["company_sub"]:
        _draw_fit(
            draw,
            (154, 94),
            face["company_sub"],
            width - 154 - 60,
            12,
            muted,
            min_size=8,
        )
    draw.line([56, 146, width - 56, 146], fill=palette["subtle"], width=2)
    qrs = face["qrs"]
    qr_px = _qr_block_size(qrs, 160, 122)
    if qrs:
        total = qr_px * len(qrs) + 14 * (len(qrs) - 1)
        qr_x = width - 56 - total
        qr_y = height - 54 - qr_px
        _draw_qrs(
            canvas,
            draw,
            qrs,
            qr_x,
            qr_y,
            qr_px,
            direction="horizontal",
            gap=14,
        )
        right = qr_x - 26
    else:
        right = width - 56
    y = 174
    if face["name"]:
        _draw_fit(
            draw,
            (56, 172),
            face["name"],
            right - 56,
            52,
            ink,
            family="serif",
            bold=True,
            min_size=22,
        )
        y = 246
    elif face["slogan"]:
        _draw_fit(
            draw,
            (56, 178),
            face["slogan"],
            right - 56,
            28,
            ink,
            family="serif",
            bold=True,
            min_size=13,
        )
        y = 242
    if face["role"]:
        _draw_fit(
            draw,
            (58, y),
            face["role"],
            right - 58,
            21,
            accent,
            bold=True,
            min_size=10,
        )
        y += 48
    lines = face["lines"]
    end = y
    if lines:
        start = max(y, 206) if not face["name"] else y
        if not face["name"] and not face["slogan"]:
            start = 178
        avail = height - start - 46
        gap = min(31, avail / max(1, len(lines)))
        size = max(12, min(18, int(gap * 0.64)))
        end = _draw_lines(
            draw,
            58,
            start,
            lines,
            right - 58,
            size,
            ink,
            gap,
        )
    if (
        face["slogan"]
        and (face["name"] or not face["slogan"])
        and (not lines or end < height - 46)
    ):
        _draw_fit(
            draw,
            (58, height - 50),
            face["slogan"],
            right - 58,
            15,
            accent,
            bold=True,
            min_size=9,
        )


_LAYOUTS = {
    "classic": _layout_classic,
    "top_band": _layout_top_band,
    "minimal": _layout_minimal,
    "dark": _layout_dark,
    "diagonal": _layout_diagonal,
    "duo": _layout_duo,
    "vertical": _layout_vertical,
    "stamp": _layout_stamp,
}


def render_face(spec: SampleCard, side: str) -> Image.Image:
    """Render the flat front or back of one fictional card.

    Args:
        spec: Card specification from `CARD_SPECS`.
        side: Either ``front`` or ``back``.

    Returns:
        The flat RGB card image at its layout size.

    Raises:
        ValueError: If `side` is not ``front`` or ``back``.
    """
    if side not in {"front", "back"}:
        raise ValueError(f"unknown side: {side}")
    front, back = _resolve_split(spec)
    conf = front if side == "front" else back
    face = _build_face(spec, side, conf)
    palette = _palette(spec)
    if spec.layout == "vertical":
        width, height = VERTICAL_W, VERTICAL_H
    else:
        width, height = CARD_W, CARD_H
    canvas = Image.new("RGB", (width, height), palette["bg"])
    draw = ImageDraw.Draw(canvas)
    _LAYOUTS[spec.layout](canvas, draw, face, palette, width, height)
    return canvas


def _scene_colors(
    scene: str,
) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    """Return RGB top and bottom background colours for a scene."""
    base = scene
    if base == "glare":
        base = "desk_warm"
    table = {
        "desk_warm": ((208, 194, 176), (150, 136, 118)),
        "desk_gray": ((188, 191, 196), (118, 123, 130)),
        "fabric_blue": ((66, 96, 136), (30, 52, 82)),
        "dark_slate": ((88, 96, 106), (42, 48, 56)),
    }
    return table.get(base, table["desk_warm"])


def _make_background(
    width: int,
    height: int,
    scene: str,
    rng: random.Random,
) -> np.ndarray:
    """Create a noisy BGR background gradient for a photo scene."""
    top_rgb, bottom_rgb = _scene_colors(scene)
    top = np.array(
        cv2.cvtColor(np.uint8([[top_rgb]]), cv2.COLOR_RGB2BGR)[0, 0],
        dtype=np.float32,
    )
    bottom = np.array(
        cv2.cvtColor(np.uint8([[bottom_rgb]]), cv2.COLOR_RGB2BGR)[0, 0],
        dtype=np.float32,
    )
    grad = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
    bg = top * (1 - grad) + bottom * grad
    bg = np.repeat(bg, width, axis=1)
    x = np.arange(width, dtype=np.float32)[None, :, None]
    stripes = np.sin(x / rng.uniform(18, 42)) * rng.uniform(1.2, 3.0)
    bg = bg + stripes
    noise = np.random.default_rng(rng.randint(0, 10**6)).normal(0, 5, bg.shape)
    return np.clip(bg + noise, 0, 255).astype(np.uint8)


def make_card_photo(
    card: Image.Image, rng: random.Random, scene: str = "desk_warm"
) -> np.ndarray:
    """Place one flat card into a deterministic photo-like scene.

    Args:
        card: Flat rendered card image.
        rng: Seeded generator so output is reproducible.
        scene: Scene name such as ``desk_warm``, ``fabric_blue`` or ``scan``.

    Returns:
        A BGR image ready to encode as JPEG.
    """
    if scene == "scan":
        return cv2.cvtColor(np.array(card), cv2.COLOR_RGB2BGR)

    card_w, card_h = card.size
    if card_w >= card_h:
        canvas_w, canvas_h = 1600, 1200
        half_w = rng.uniform(430, 500)
        half_h = half_w * card_h / card_w * rng.uniform(0.94, 1.06)
        jitter = lambda: rng.uniform(-36, 36)  # noqa: E731
    else:
        canvas_w, canvas_h = 1300, 1600
        half_h = rng.uniform(560, 650)
        half_w = half_h * card_w / card_h * rng.uniform(0.94, 1.06)
        jitter = lambda: rng.uniform(-32, 32)  # noqa: E731

    bg = _make_background(canvas_w, canvas_h, scene, rng)
    src = np.array(
        [[0, 0], [card_w - 1, 0], [card_w - 1, card_h - 1], [0, card_h - 1]],
        dtype=np.float32,
    )
    cx, cy = canvas_w / 2, canvas_h / 2
    dst = np.array(
        [
            [cx - half_w + jitter(), cy - half_h + jitter()],
            [cx + half_w + jitter(), cy - half_h + jitter()],
            [cx + half_w + jitter(), cy + half_h + jitter()],
            [cx - half_w + jitter(), cy + half_h + jitter()],
        ],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(src, dst)
    card_bgr = cv2.cvtColor(np.array(card), cv2.COLOR_RGB2BGR)
    warped = cv2.warpPerspective(
        card_bgr,
        matrix,
        (canvas_w, canvas_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0),
    )
    mask = cv2.warpPerspective(
        np.full((card_h, card_w), 255, np.uint8),
        matrix,
        (canvas_w, canvas_h),
        flags=cv2.INTER_NEAREST,
    )
    shadow = cv2.GaussianBlur(mask, (0, 0), 17)
    shadow = (shadow / 255.0 * 88).astype(np.uint8)
    bg = np.clip(bg.astype(np.int16) - shadow[..., None], 0, 255).astype(
        np.uint8
    )
    out = bg.copy()
    out[mask > 0] = warped[mask > 0]

    if scene == "glare":
        glare = np.zeros_like(mask)
        offset = int(canvas_w * 0.18)
        cv2.line(
            glare,
            (int(cx - offset), int(cy + half_h * 1.2)),
            (int(cx + offset), int(cy - half_h * 1.2)),
            255,
            thickness=int(canvas_w * 0.09),
        )
        glare = cv2.GaussianBlur(glare, (0, 0), 38)
        gate = (glare / 255.0 * (mask / 255.0) * 54)[..., None]
        out = np.clip(out.astype(np.float32) + gate, 0, 255).astype(np.uint8)

    k = rng.choice([3, 3, 5])
    out = cv2.GaussianBlur(out, (k, k), 0)
    out = np.clip(
        out.astype(np.int16)
        + np.random.default_rng(rng.randint(0, 10**6)).normal(
            0, 3.5, out.shape
        ),
        0,
        255,
    ).astype(np.uint8)
    if rng.random() < 0.5:
        angle = rng.uniform(-4.5, 4.5)
        rotation = cv2.getRotationMatrix2D(
            (canvas_w / 2, canvas_h / 2), angle, 1.0
        )
        out = cv2.warpAffine(
            out,
            rotation,
            (canvas_w, canvas_h),
            borderMode=cv2.BORDER_REPLICATE,
        )
    return out


def _clean_name(name: str) -> str:
    """Remove spaces between CJK characters while preserving Latin gaps."""
    return re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", name)


def _digits(value: str) -> str:
    """Return only decimal digits from a phone-like string."""
    return re.sub(r"\D", "", value)


def _expected_mobile(value: str) -> str:
    """Normalize a mobile number for the labels file."""
    digits = _digits(value)
    if len(digits) == 13 and digits.startswith("086"):
        digits = digits[3:]
    if len(digits) == 13 and digits.startswith("86"):
        digits = digits[2:]
    return digits


def _expected_landline(value: str) -> str:
    """Normalize a Chinese landline or fall back to digits for intl numbers."""
    digits = _digits(value)
    raw_digits = digits
    had_86 = False
    if len(digits) in (12, 13) and digits.startswith("86"):
        digits = digits[2:]
        had_86 = True
    if had_86 and len(digits) == 10 and not digits.startswith("0"):
        digits = "0" + digits
    if 10 <= len(digits) <= 12 and digits.startswith("0"):
        for area_len in (3, 4):
            if len(digits) - area_len in (7, 8):
                return f"{digits[:area_len]}-{digits[area_len:]}"
    return raw_digits


def _expected_website(value: str) -> str:
    """Normalize a website value like the extraction pipeline does."""
    text = re.sub(r"^https?://", "", value.strip(), flags=re.I)
    text = re.sub(r"^www\.", "", text, flags=re.I).rstrip("/")
    return text.lower()


def _expected_address(value: str) -> str:
    """Normalize whitespace in an address value for labels."""
    if re.search(r"[\u3400-\u9fff]", value):
        return re.sub(r"\s+", "", value)
    return re.sub(r"\s+", " ", value).strip()


def expected_labels(spec: SampleCard) -> dict[str, str]:
    """Build the expected extraction values for one sample card.

    Args:
        spec: Card specification from `CARD_SPECS`.

    Returns:
        Field values matching the repository's label file conventions.
    """
    contacts = spec.contacts
    kinds: list[str] = []
    wx_payloads: list[str] = []
    for kind, payload, _ in spec.qrs:
        label = QR_KINDS.get(kind, "")
        if kind in {"personal", "enterprise"}:
            if label not in kinds:
                kinds.append(label)
            wx_payloads.append(payload)
    out = {
        "name": spec.expected_name or _clean_name(spec.name),
        "company": spec.company or spec.company_en,
        "department": spec.department or spec.department_en,
        "title": spec.title or spec.title_en,
        "mobile": _expected_mobile(contacts.get("mobile", "")),
        "landline": _expected_landline(contacts.get("landline", "")),
        "fax": _expected_landline(contacts.get("fax", "")),
        "email": contacts.get("email", "").lower(),
        "website": _expected_website(contacts.get("website", "")),
        "wechat": contacts.get("wechat", ""),
        "address": _expected_address(contacts.get("address", "")),
        "qr_wx_type": "+".join(kinds),
        "qr_wx": "\n".join(wx_payloads),
    }
    out.update(spec.expected_overrides)
    return out


def _file_names(spec: SampleCard) -> tuple[str, str]:
    """Return the front and back JPEG file names for one card."""
    prefix = f"card_{spec.number:02d}_{spec.slug}"
    return f"{prefix}_front.jpg", f"{prefix}_back.jpg"


def write_samples(
    out_dir: Path,
    seed: int = DEFAULT_SEED,
    specs: list[SampleCard] | None = None,
) -> list[Path]:
    """Render the sample cards, write JPEGs and a matching labels file.

    Args:
        out_dir: Destination directory, created when missing.
        seed: Seed for the deterministic photo simulation.
        specs: Cards to generate; defaults to every card in `CARD_SPECS`.

    Returns:
        Paths of all written JPEG files in generation order.
    """
    selected = list(CARD_SPECS if specs is None else specs)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    labels: list[dict[str, Any]] = []
    for spec in selected:
        front_name, back_name = _file_names(spec)
        names = {"front": front_name, "back": back_name}
        for side_index, side in enumerate(("front", "back")):
            face = render_face(spec, side)
            scene = (
                spec.back_scene
                if side == "back" and spec.back_scene
                else spec.scene
            )
            rng = random.Random(seed + spec.number * 101 + side_index)
            photo = make_card_photo(face, rng, scene)
            ok, buf = cv2.imencode(
                ".jpg", photo, [int(cv2.IMWRITE_JPEG_QUALITY), 88]
            )
            if not ok:
                raise RuntimeError("JPEG encoding failed")
            path = out_dir / names[side]
            path.write_bytes(buf.tobytes())
            written.append(path)
        labels.append(
            {
                "id": f"{spec.number:02d}_{spec.slug}",
                "file": front_name,
                "files": [front_name, back_name],
                "front": front_name,
                "back": back_name,
                "layout": spec.layout,
                "scene": spec.scene,
                "notes": spec.notes,
                "expected": expected_labels(spec),
            }
        )
    labels_path = out_dir / "labels.json"
    labels_path.write_text(
        json.dumps(labels, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return written


def main() -> int:
    """Generate the sample cards from command-line arguments.

    Returns:
        Process exit code, always zero on success.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("samples"))
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--count",
        type=int,
        default=len(CARD_SPECS),
        help="number of cards to generate",
    )
    args = parser.parse_args()
    selected = CARD_SPECS[: max(1, min(args.count, len(CARD_SPECS)))]
    paths = write_samples(args.out, seed=args.seed, specs=selected)
    print(
        f"已生成 {len(selected)} 张名片，共 {len(paths)} 张正反面图片："
        f"{args.out}"
    )
    print(f"标注已写入：{args.out / 'labels.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

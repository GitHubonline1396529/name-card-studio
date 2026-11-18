r"""Generate synthetic business cards for tests and manual smoke runs.

The factory renders a flat card layout, places it on a noisy desk with
perspective, shadow and blur, and can write a labelled dataset next to the
images. Tests import the helpers directly; developers can also run the module:

    python tests/card_factory.py
    python tests/card_factory.py --out samples --count 5
"""

from __future__ import annotations

import argparse
import json
import os
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_ENV = "NAME_CARD_TEST_FONT"
FONT_CANDIDATES: list[tuple[str, int | None]] = [
    # Windows
    (r"C:\Windows\Fonts\msyh.ttc", 0),
    (r"C:\Windows\Fonts\msyhbd.ttc", 0),
    (r"C:\Windows\Fonts\simhei.ttf", None),
    (r"C:\Windows\Fonts\simsun.ttc", 0),
    # macOS
    ("/System/Library/Fonts/PingFang.ttc", 0),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
    # Linux
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
    ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
]

CARDS = [
    {
        "company": "北京星河科技有限公司",
        "company_en": "BEIJING XINGHE TECHNOLOGY CO., LTD.",
        "name": "张 伟",
        "dept": "研发部",
        "title": "技术总监",
        "lines": [
            "手机：138 0013 8000",
            "电话：010-8888 6666    传真：010-8888 6667",
            "邮箱：zhangwei@xinghe-tech.com",
            "网址：www.xinghe-tech.com",
            "微信：zhangwei_tech",
            "地址：北京市朝阳区建国路 88 号现代城 A 座 1801",
        ],
        "accent": (24, 74, 160),
        "qrcodes": [
            ("personal", "https://u.wechat.com/EJ3kL9mNpQ2rS8tUvWxY", True)
        ],
        "expected": {
            "name": "张伟",
            "company": "北京星河科技有限公司",
            "department": "研发部",
            "title": "技术总监",
            "mobile": "13800138000",
            "landline": "010-88886666",
            "fax": "010-88886667",
            "email": "zhangwei@xinghe-tech.com",
            "website": "xinghe-tech.com",
            "wechat": "zhangwei_tech",
            "address": "北京市朝阳区建国路88号现代城A座1801",
            "qr_wx_type": "个人微信",
            "qr_wx": "https://u.wechat.com/EJ3kL9mNpQ2rS8tUvWxY",
        },
    },
    {
        "company": "上海云图设计有限公司",
        "company_en": "SHANGHAI YUNTU DESIGN CO., LTD.",
        "name": "李 静",
        "dept": "市场部",
        "title": "市场经理",
        "lines": [
            "Mobile: 139 1234 5678",
            "Tel: 021-5566 7788",
            "Email: lijing@yuntu.design",
            "Web: yuntu.design",
            "地址：上海市静安区南京西路 1266 号恒隆广场 2 期 30 层",
        ],
        "accent": (176, 58, 46),
        "qrcodes": [("website", "https://www.yuntu.design", False)],
        "expected": {
            "name": "李静",
            "company": "上海云图设计有限公司",
            "department": "市场部",
            "title": "市场经理",
            "mobile": "13912345678",
            "landline": "021-55667788",
            "fax": "",
            "email": "lijing@yuntu.design",
            "website": "yuntu.design",
            "wechat": "",
            "address": "上海市静安区南京西路1266号恒隆广场2期30层",
            "qr_wx_type": "",
            "qr_wx": "",
        },
    },
    {
        "company": "深圳诺瓦机器人有限公司",
        "company_en": "SHENZHEN NOVA ROBOTICS CO., LTD.",
        "name": "Emily Chen",
        "dept": "Business Development",
        "title": "Business Development Manager",
        "lines": [
            "+86 186 8888 1234",
            "emily.chen@novarobotics.com",
            "www.novarobotics.com",
            "地址：深圳市南山区科技园科苑路 15 号",
        ],
        "accent": (26, 122, 96),
        "qrcodes": [
            (
                "enterprise",
                "https://work.weixin.qq.com/ca/cawcde8f7a6b5c4d3e2f1a0b",
                False,
            )
        ],
        "expected": {
            "name": "Emily Chen",
            "company": "深圳诺瓦机器人有限公司",
            "department": "Business Development",
            "title": "Business Development Manager",
            "mobile": "18688881234",
            "landline": "",
            "fax": "",
            "email": "emily.chen@novarobotics.com",
            "website": "novarobotics.com",
            "wechat": "",
            "address": "深圳市南山区科技园科苑路15号",
            "qr_wx_type": "企业微信",
            "qr_wx": ("https://work.weixin.qq.com/ca/cawcde8f7a6b5c4d3e2f1a0b"),
        },
    },
    {
        "company": "杭州数联智能科技有限公司",
        "company_en": "HANGZHOU SHULIAN AI TECHNOLOGY CO., LTD.",
        "name": "王 磊",
        "dept": "销售部",
        "title": "大客户经理",
        "lines": [
            "手机：137 5710 8899",
            "电话：0571-8666 8899",
            "邮箱：wanglei@shulian-ai.com",
            "网址：www.shulian-ai.com",
            "微信：wanglei_shulian",
            "地址：杭州市余杭区文一西路 998 号海创园 5 号楼",
        ],
        "accent": (122, 74, 26),
        "qrcodes": [
            ("personal", "https://u.wechat.com/Fk7Hq2WmZp4Nc8Vb3Rt6", True),
            (
                "enterprise",
                "https://work.weixin.qq.com/ca/cawcde1f2e3d4c5b6a7f8e9d",
                False,
            ),
        ],
        "expected": {
            "name": "王磊",
            "company": "杭州数联智能科技有限公司",
            "department": "销售部",
            "title": "大客户经理",
            "mobile": "13757108899",
            "landline": "0571-86668899",
            "fax": "",
            "email": "wanglei@shulian-ai.com",
            "website": "shulian-ai.com",
            "wechat": "wanglei_shulian",
            "address": "杭州市余杭区文一西路998号海创园5号楼",
            "qr_wx_type": "个人微信+企业微信",
            "qr_wx": (
                "https://u.wechat.com/Fk7Hq2WmZp4Nc8Vb3Rt6\n"
                "https://work.weixin.qq.com/ca/cawcde1f2e3d4c5b6a7f8e9d"
            ),
        },
    },
]

CARD_W, CARD_H = 900, 570
DEFAULT_SEED = 20261117


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Return the first available font at the requested size.

    Args:
        size: Font size in pixels.
        bold: Prefer a bold face when one is available.

    Returns:
        A usable font; Pillow's bundled default when no candidate exists.
    """
    override = os.environ.get(FONT_ENV)
    candidates = [(override, 0)] if override else FONT_CANDIDATES
    ordered = candidates[1:] + candidates[:1] if bold else candidates
    for path, index in ordered:
        if not Path(path).exists():
            continue
        try:
            if index is not None:
                return ImageFont.truetype(path, size, index=index)
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _fit_text(
    d: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    max_width: int,
    size: int,
    fill,
    bold: bool = False,
    min_size: int = 14,
) -> None:
    """Shrink the font until one line fits inside `max_width`."""
    while size > min_size:
        font = _font(size, bold=bold)
        if d.textlength(text, font=font) <= max_width:
            break
        size -= 1
    d.text(xy, text, font=_font(size, bold=bold), fill=fill)


def make_qr(data: str, px: int, logo: bool = False) -> Image.Image:
    """Build a QR sticker; `logo=True` mimics the WeChat mark.

    Args:
        data: Payload encoded in the symbol.
        px: Side length of the square image in pixels.
        logo: Whether to paint a small centred logo over the code.

    Returns:
        An RGB QR image.
    """
    import qrcode

    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=2,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color=(18, 18, 18), back_color="white").convert(
        "RGB"
    )
    img = img.resize((px, px), Image.NEAREST)
    if logo:
        d = ImageDraw.Draw(img)
        box = int(px * 0.22)
        x0, y0 = (px - box) // 2, (px - box) // 2
        d.rounded_rectangle(
            [x0, y0, x0 + box, y0 + box], radius=int(box * 0.28), fill="white"
        )
        mark = int(box * 0.68)
        mx, my = (px - mark) // 2, (px - mark) // 2
        d.rounded_rectangle(
            [mx, my, mx + mark, my + mark],
            radius=int(mark * 0.3),
            fill=(7, 193, 96),
        )
        dot = int(mark * 0.26)
        d.ellipse(
            [
                mx + int(mark * 0.14),
                my + int(mark * 0.14),
                mx + int(mark * 0.14) + dot,
                my + int(mark * 0.14) + dot,
            ],
            fill="white",
        )
        d.ellipse(
            [
                mx + mark - int(mark * 0.14) - dot,
                my + int(mark * 0.14),
                mx + mark - int(mark * 0.14),
                my + int(mark * 0.14) + dot,
            ],
            fill="white",
        )
    return img


def render_card(spec: dict) -> Image.Image:
    """Draw one flat card layout from a specification dict.

    Args:
        spec: Company, person, contact lines, accent colour and QR codes.

    Returns:
        The rendered card image.
    """
    img = Image.new("RGB", (CARD_W, CARD_H), "white")
    d = ImageDraw.Draw(img)
    accent = spec["accent"]

    d.rectangle(
        [0, 0, CARD_W - 1, CARD_H - 1], outline=(232, 232, 232), width=2
    )
    d.rectangle([0, 0, 14, CARD_H], fill=accent)

    d.rounded_rectangle([56, 62, 138, 144], radius=18, fill=accent)
    d.text((72, 78), "星", font=_font(42, bold=True), fill="white")

    d.text(
        (162, 64), spec["company"], font=_font(38, bold=True), fill=(28, 28, 28)
    )
    d.text((164, 118), spec["company_en"], font=_font(15), fill=(120, 120, 120))

    d.line([56, 196, CARD_W - 56, 196], fill=(226, 226, 226), width=2)

    # Keep the text column clear of the QR stickers on the right.
    qrs = spec.get("qrcodes") or []
    qr_px = 150 if len(qrs) > 1 else 160
    left_max = (CARD_W - 56 - qr_px - 20 - 56) if qrs else (CARD_W - 56 - 60)
    start_y = 232 if len(qrs) > 1 else 248

    _fit_text(d, (56, 228), spec["name"], left_max, 58, (20, 20, 20), bold=True)
    title = f"{spec['dept']} · {spec['title']}"
    _fit_text(d, (60, 318), title, left_max, 26, accent)

    for i, (_, data, logo) in enumerate(qrs):
        tile = make_qr(data, qr_px, logo=logo)
        x0 = CARD_W - 56 - qr_px
        y0 = start_y + i * (qr_px + 18)
        img.paste(tile, (x0, y0))
        d.rectangle(
            [x0 - 1, y0 - 1, x0 + qr_px, y0 + qr_px], outline=(214, 214, 214)
        )

    y = 380
    for line in spec["lines"]:
        size = 19 if qrs else (23 if len(line) <= 34 else 21)
        _fit_text(d, (60, y), line, left_max, size, (58, 58, 58))
        y += 30 if qrs else 33

    if not qrs:
        d.ellipse(
            [CARD_W - 190, CARD_H - 150, CARD_W - 90, CARD_H - 50],
            outline=accent,
            width=3,
        )
    return img


def make_photo(card: Image.Image, rng: random.Random) -> np.ndarray:
    """Place a flat card on a noisy desk with perspective, shadow and blur.

    Args:
        card: Rendered card image.
        rng: Seeded random generator so output is reproducible.

    Returns:
        A BGR photo that looks like a handheld phone shot.
    """
    canvas_w, canvas_h = 1600, 1200
    top = np.array([rng.randint(150, 200)] * 3, dtype=np.float32)
    bottom = top * 0.7
    grad = np.linspace(0, 1, canvas_h, dtype=np.float32)[:, None, None]
    bg = top * (1 - grad) + bottom * grad
    bg = np.repeat(bg, canvas_w, axis=1)
    noise = np.random.default_rng(rng.randint(0, 10**6)).normal(0, 6, bg.shape)
    bg = np.clip(bg + noise, 0, 255).astype(np.uint8)

    src = np.array(
        [[0, 0], [CARD_W - 1, 0], [CARD_W - 1, CARD_H - 1], [0, CARD_H - 1]],
        dtype=np.float32,
    )

    cx, cy = canvas_w / 2, canvas_h / 2
    half_w = rng.uniform(430, 500)
    half_h = half_w * CARD_H / CARD_W * rng.uniform(0.95, 1.05)
    jitter = lambda: rng.uniform(-34, 34)  # noqa: E731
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
    card_np = cv2.cvtColor(np.array(card), cv2.COLOR_RGB2BGR)
    warped = cv2.warpPerspective(
        card_np,
        matrix,
        (canvas_w, canvas_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0),
    )
    mask = cv2.warpPerspective(
        np.full((CARD_H, CARD_W), 255, np.uint8),
        matrix,
        (canvas_w, canvas_h),
        flags=cv2.INTER_NEAREST,
    )

    shadow = cv2.GaussianBlur(mask, (0, 0), 18)
    shadow = (shadow / 255.0 * 90).astype(np.uint8)
    bg = np.clip(bg.astype(np.int16) - shadow[..., None], 0, 255).astype(
        np.uint8
    )

    out = bg.copy()
    out[mask > 0] = warped[mask > 0]

    k = rng.choice([3, 3, 5])
    out = cv2.GaussianBlur(out, (k, k), 0)
    out = np.clip(
        out.astype(np.int16)
        + np.random.default_rng(rng.randint(0, 10**6)).normal(0, 4, out.shape),
        0,
        255,
    )
    out = out.astype(np.uint8)

    if rng.random() < 0.5:
        angle = rng.uniform(-6, 6)
        m = cv2.getRotationMatrix2D((canvas_w / 2, canvas_h / 2), angle, 1.0)
        out = cv2.warpAffine(
            out, m, (canvas_w, canvas_h), borderMode=cv2.BORDER_REPLICATE
        )
    return out


def expected_labels(spec: dict) -> dict[str, str]:
    """Return the labelled fields for one card specification.

    Args:
        spec: A card specification from `CARDS`.

    Returns:
        Field values as the extraction pipeline should report them.
    """
    return dict(spec["expected"])


def write_dataset(
    out_dir: Path, count: int | None = None, seed: int = DEFAULT_SEED
) -> list[Path]:
    """Render photos into a directory and write a matching `labels.json`.

    Args:
        out_dir: Destination directory, created when missing.
        count: Number of photos to generate; defaults to one per card.
        seed: Seed for the perspective, noise and blur simulation.

    Returns:
        Paths of the written JPEG files, in generation order.
    """
    count = len(CARDS) if count is None else count
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    paths: list[Path] = []
    labels: list[dict] = []
    for i in range(count):
        spec = CARDS[i % len(CARDS)]
        card = render_card(spec)
        photo = make_photo(card, rng)
        filename = f"名片_{i + 1:02d}_{spec['name'].replace(' ', '')}.jpg"
        path = out_dir / filename
        ok, buf = cv2.imencode(
            ".jpg", photo, [int(cv2.IMWRITE_JPEG_QUALITY), 88]
        )
        if not ok:
            raise RuntimeError("JPEG 编码失败")
        # Write bytes instead of cv2.imwrite so non-ASCII names survive.
        path.write_bytes(buf.tobytes())
        paths.append(path)
        labels.append({"file": filename, "expected": expected_labels(spec)})
    (out_dir / "labels.json").write_text(
        json.dumps(labels, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return paths


def main() -> None:
    """Generate the requested number of sample photos and labels."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("samples"))
    parser.add_argument("--count", type=int, default=len(CARDS))
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    for path in write_dataset(args.out, count=args.count, seed=args.seed):
        print(f"已生成：{path}")
    print(f"标注已写入：{args.out / 'labels.json'}")


if __name__ == "__main__":
    main()

"""HARIBOW Online School インスタ素材の共通デザイン（色・フォント・部品）。

方針：くすみ紺×アイボリーの2色＋差し色の赤を少しだけ。標準絵文字・個人名は使わない。
"""
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "assets" / "fonts"
LOGO_BLACK = Path("/Users/apple/projects/haribow/assets/haribow-logo.png")
LOGO_WHITE = Path("/Users/apple/projects/haribow/assets/haribow-logo-white.png")

NAVY = (31, 41, 76)        # #1f294c
INK = (8, 20, 36)          # #081424
IVORY = (228, 227, 223)    # #e4e3df
PAPER = (242, 239, 233)
RED = (189, 46, 30)        # #bd2e1e
MUTED = (151, 151, 143)    # #97978f

BRAND = "HARIBOW Online School"


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    f = {
        "black": "ZenKakuGothicNew-Black.ttf",
        "bold": "ZenKakuGothicNew-Bold.ttf",
        "medium": "ZenKakuGothicNew-Medium.ttf",
        "latin": "ArchivoBlack-Regular.ttf",
        "mono": "SpaceMono-Bold.ttf",
    }[kind]
    return ImageFont.truetype(str(FONT / f), size)


def logo(width: int, white: bool = False) -> Image.Image:
    im = Image.open(LOGO_WHITE if white else LOGO_BLACK).convert("RGBA")
    return im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)


KINSOKU = "、。，．）」』！？ー…・ァィゥェォッャュョヮ"


def wrap(draw: ImageDraw.ImageDraw, text: str, f, max_w: int) -> list[str]:
    """日本語を幅で折り返す。行頭に句読点・閉じ括弧が来ないようにする。"""
    import re as _re
    lines = []
    for para in text.split("\n"):
        cur = ""
        # 英数字の単語（HARIBOW, 2,000 など）は分けずに1かたまりで扱う
        for tok in _re.findall(r"[A-Za-z0-9¥,.+%/#]+|.", para):
            if draw.textlength(cur + tok, font=f) <= max_w:
                cur += tok
            elif tok in KINSOKU and len(cur) >= 2:
                # 行頭禁則：はみ出させず、直前の1文字ごと次の行へ追い出す
                lines.append(cur[:-1])
                cur = cur[-1] + tok
            else:
                lines.append(cur)
                cur = tok
        lines.append(cur)
    # 最終行が2文字以下（「る。」だけ等）になったら、前の行から2文字送って見た目を整える
    for i in range(1, len(lines)):
        if 0 < len(lines[i]) <= 2 and len(lines[i - 1]) > 6 and not re.match(r"^[A-Za-z0-9]", lines[i - 1][-2:]):
            lines[i] = lines[i - 1][-2:] + lines[i]
            lines[i - 1] = lines[i - 1][:-2]
    return lines


def text_block(draw, xy, text, f, fill, max_w, line_gap=1.45) -> int:
    x, y = xy
    lh = int(f.size * line_gap)
    for ln in wrap(draw, text, f, max_w):
        draw.text((x, y), ln, font=f, fill=fill)
        y += lh
    return y


def label(draw, xy, text, fill=MUTED, size=30):
    """英字の小見出し（等幅・字間広め）。"""
    f = font("mono", size)
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=f, fill=fill)
        x += draw.textlength(ch, font=f) + size * 0.12
    return x


def brand_footer(img: Image.Image, dark_bg: bool, y: int | None = None):
    d = ImageDraw.Draw(img)
    W, H = img.size
    y = 1560 if y is None else y  # ストーリーの下250pxは返信欄に隠れるので上げる
    col = IVORY if dark_bg else NAVY
    lg = logo(120, white=dark_bg)
    img.paste(lg, (72, y - lg.height // 2 - 6), lg)
    label(d, (72 + 140, y - 16), BRAND.upper(), fill=col, size=26)

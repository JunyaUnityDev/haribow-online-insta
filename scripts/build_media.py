"""投稿素材をまとめて作る（ローカル実行・ffmpeg必須）。

  uv run --with pillow --with pyyaml scripts/build_media.py [--only dict|choreo|cards|carousel] [--sample]

出力：media/ 以下（GitHub Pages で配信）と content/manifest.json（投稿の一覧）。
GitHub Actions 側は manifest.json と schedule のルールだけを見て投稿する。
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).parent))
from design import (BRAND, wrap as _w, FONT, INK, IVORY, MUTED, NAVY, PAPER, RED, ROOT, brand_footer, font, label, logo,
                    text_block, wrap)

SRC_ROAD = Path("/Users/apple/projects/haribow/haribow-yutty-roadmap")
SRC_LIB = Path("/Users/apple/projects/haribow/online_lesson/コレオライブラリ")
MEDIA = ROOT / "media"
CONTENT = ROOT / "content"
W, H = 1080, 1920

DICT_SLUG = {"オーヴ": "ove", "スライド": "slide", "ペダル": "pedal", "3ステップ": "step3", "ヒールロック": "heellock",
             "ラグジャンプ": "rag", "トリプ": "trip", "スイング": "swing", "レット": "let", "ZDステップ": "zd",
             "空中ヒット": "airhit", "ボディポップ": "bodypop", "ポップジャンプ": "popjump", "ダウン": "down"}
ROAD_TECHS = ["オーヴ", "スライド", "ペダル", "3ステップ", "ヒールロック", "ラグジャンプ", "トリプ"]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(" ".join(map(str, cmd))[:300] + "\n" + r.stderr[-1500:])


def duration(p) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())



# ---------- 部品 ----------
# インスタの隠れる範囲：リールは下20%（y>1536）と右端（x>960）、ストーリーは上下250px。大事なものはそこに置かない。

def gradient(img, top: bool, height: int, alpha: int):
    g = Image.new("L", (1, height))
    for y in range(height):
        t = y / height
        g.putpixel((0, y), int(alpha * ((1 - t) if top else t) ** 1.6))
    g = g.resize((img.width, height))
    shade = Image.new("RGBA", (img.width, height), INK + (0,))
    shade.putalpha(g)
    img.alpha_composite(shade, (0, 0 if top else img.height - height))


def fit_font(d, txt, kind, size, max_w):
    while d.textlength(txt, font=font(kind, size)) > max_w and size > 20:
        size -= 2
    return font(kind, size)


def fit_lines(d, text, kind, size, max_w, min_size=48):
    """明示的な改行ごとに1行で収まるまで文字を小さくする（見出しが変な所で折れないように）。"""
    while size > min_size and any(d.textlength(ln, font=font(kind, size)) > max_w for ln in text.split("\n")):
        size -= 4
    return font(kind, size)


def price_row(d, x0, x1, y, name, price, note, name_size=44, price_size=58, note_size=30):
    """プラン1行：名前（左）・価格＋/月（右）・説明（下）。"""
    d.line([(x0, y), (x1, y)], fill=MUTED, width=2)
    d.text((x0, y + 30), name, font=font("bold", name_size), fill=IVORY)
    fp, fu = font("latin", price_size), font("bold", int(price_size * 0.5))
    unit = "/月 税込"
    uw = d.textlength(unit, font=fu)
    pw = d.textlength(price, font=fp)
    d.text((x1 - uw - pw - 6, y + 18), price, font=fp, fill=IVORY)
    d.text((x1 - uw, y + 18 + price_size - int(price_size * 0.5) - 4), unit, font=fu, fill=MUTED)
    yy = y + 30 + name_size + 22
    for part in note.split("\n"):
        col = (232, 120, 100) if part.startswith("＋") else MUTED  # フィードバックプランの上乗せ分だけ差し色（紺の上で読める明るさ）
        yy = text_block(d, (x0, yy), part, font("bold" if part.startswith("＋") else "medium", note_size), col, x1 - x0, line_gap=1.5)
    return yy + 18


def outro_png(path: Path):
    """リールの最後2.2秒。読めるのは2行まで：オファーと行き先。"""
    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im)
    lg = logo(300, white=True)
    im.paste(lg, ((W - lg.width) // 2, 470), lg)
    l1, l2 = "技を、1つずつ。", "月2,000円（税込）から"
    f1 = fit_font(d, l1, "black", 96, W - 200)
    d.text(((W - d.textlength(l1, font=f1)) / 2, 900), l1, font=f1, fill=IVORY)
    f2 = font("bold", 56)
    d.text(((W - d.textlength(l2, font=f2)) / 2, 1030), l2, font=f2, fill=IVORY)
    d.line([(W / 2 - 60, 1150), (W / 2 + 60, 1150)], fill=RED, width=5)
    l3 = "プロフィールのリンクから"
    f3 = font("bold", 42)
    d.text(((W - d.textlength(l3, font=f3)) / 2, 1190), l3, font=f3, fill=IVORY)
    im.save(path)


BGMS = [ROOT / "assets" / "bgm" / f"bgm_{k}.mp3" for k in ("a", "b", "c")]  # JUNYA選定 2026/12/01（A・B・Cを順番に）


def encode_with_overlay(src: Path, overlay: Path, out: Path, t0=0.0, t1=None, outro: Path | None = None, bgm_idx=0):
    """元動画を1080x1920に拡大し、透過PNGを重ね、BGM（元の市販曲は捨てる）を付け、最後にアウトロ画像を2.2秒足す。"""
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = (t1 or duration(src)) - t0
    vf = "[0:v]scale=1080:1920:flags=lanczos,setsar=1,fps=30[b];[b][1:v]overlay=0:0[v0]"
    inputs = ["-ss", f"{t0:.2f}", "-t", f"{dur:.2f}", "-i", str(src), "-loop", "1", "-t", f"{dur:.2f}", "-i", str(overlay)]
    if outro:
        inputs += ["-loop", "1", "-t", "2.2", "-i", str(outro)]
        vf += ";[2:v]scale=1080:1920,setsar=1,fps=30,fade=t=in:st=0:d=0.25[o];[v0][o]concat=n=2:v=1:a=0[v]"
        total = dur + 2.2
    else:
        vf += ";[v0]null[v]"
        total = dur
    bgm = BGMS[bgm_idx % len(BGMS)]
    ai = 3 if outro else 2
    if total > duration(bgm) - 0.5:
        # 曲より長い動画は、同じ曲を2本つないで2秒クロスフェード（つなぎ目を自然に）
        src_a = f"[{ai}:a][{ai + 1}:a]acrossfade=d=2[bg];[bg]"
        bgm_inputs = ["-i", str(bgm), "-i", str(bgm)]
    else:
        src_a = f"[{ai}:a]"
        bgm_inputs = ["-i", str(bgm)]
    vf += (f";{src_a}atrim=0:{total:.2f},asetpts=PTS-STARTPTS,volume=0.85,"
           f"afade=t=in:st=0:d=0.4,afade=t=out:st={max(total - 1.2, 0):.2f}:d=1.2,alimiter=limit=0.79:level=disabled[a]")  # level=disabled：自動で0dBまで持ち上げない
    cmd = ["ffmpeg", "-v", "error", "-y", *inputs, *bgm_inputs,
           "-filter_complex", vf + ";[v]scale=out_range=tv,format=yuv420p[vo]", "-map", "[vo]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(out)]
    run(cmd)


def frame_at(src: Path, t: float) -> Image.Image:
    tmp = Path(tempfile.mkdtemp()) / "f.png"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(src), "-frames:v", "1",
         "-vf", "scale=1080:1920:flags=lanczos", str(tmp)])
    return Image.open(tmp).convert("RGB")


# ---------- 技の解説リール ----------

def dict_overlay(path: Path, name: str, desc: str, idx: int, total: int, road: bool):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # 元動画の真ん中にある黒帯（文字入り）を、こちらのデザインの帯で覆う。帯はプロフィールの一覧でも顔になる
    band_top, band_bot = 790, 1130
    d.rectangle([0, band_top, W, band_bot], fill=NAVY + (255,))
    d.rectangle([0, band_top + 40, 8, band_bot - 40], fill=RED + (255,))
    lg = logo(96, white=True)
    im.alpha_composite(lg, (72, band_top + 28))
    label(d, (190, band_top + 52), f"TECHNIQUE {idx:02d}/{total:02d}" + ("  ·  ROADMAP" if road else ""),
          fill=MUTED, size=26)
    d.text((72, band_top + 112), name, font=fit_font(d, name, "black", 96, 880), fill=IVORY)
    text_block(d, (74, band_top + 236), desc, font("medium", 36), IVORY, 880, line_gap=1.5)
    im.save(path)


def build_dict(sample=False):
    data = json.load(open(SRC_LIB / "dict.json"))
    names = list(data)
    items = []
    tmp = Path(tempfile.mkdtemp())
    outro = tmp / "outro.png"
    outro_png(outro)
    for i, name in enumerate(names, 1):
        if sample and i > 2:
            break
        v = data[name]
        slug = DICT_SLUG[name]
        ov = tmp / f"dict_{slug}.png"
        desc = v["d"].split("。")[0].replace("“", "「").replace("”", "」") + "。"
        dict_overlay(ov, name, desc, i, len(names), v.get("road", False))
        out = MEDIA / "reels" / f"tech_{slug}.mp4"
        encode_with_overlay(SRC_ROAD / v["v"], ov, out, outro=outro, bgm_idx=i)
        items.append({"id": f"tech_{slug}", "kind": "reel", "series": "tech", "name": name, "slug": slug,
                      "road": bool(v.get("road")), "desc": v["d"].replace("足裏の下", "足の下"), "tip": v.get("tip", ""),
                      "media": [f"media/reels/tech_{slug}.mp4"], "thumb_offset": 1500})
        print("dict", name)
    return items


# ---------- コレオのリール ----------

def choreo_overlay(path: Path, no: int, techs: list[str], stars: int):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gradient(im, True, 560, 205)
    d = ImageDraw.Draw(im)
    # 上：約束の1行
    hook = f"この{len(techs)}{'つ' if len(techs) < 10 else '個'}の技で、1本。"
    label(d, (72, 300), f"CHOREO #{no:02d}", fill=IVORY, size=30)
    d.text((72, 350), hook, font=fit_font(d, hook, "black", 64, 880), fill=IVORY)
    # 中下（隠れない範囲 y≒1220〜1450, x≤900）：レベルと技の並び。明るい床でも読めるよう濃い板を敷く
    panel = Image.new("RGBA", (W, 330), NAVY + (0,))
    pg = Image.new("L", (W, 330))
    pd = ImageDraw.Draw(pg)
    for x in range(W):
        pd.line([(x, 0), (x, 330)], fill=int(205 * max(0.0, 1 - x / 980) ** 0.6))
    panel.putalpha(pg)
    im.alpha_composite(panel, (0, 1196))
    d = ImageDraw.Draw(im)
    lx = label(d, (72, 1236), "LEVEL", fill=IVORY, size=28) + 22
    for k in range(5):
        box = [lx + k * 36, 1240, lx + k * 36 + 26, 1266]
        if k < stars:
            d.rectangle(box, fill=IVORY + (255,))
        else:
            d.rectangle(box, outline=IVORY + (180,), width=2)
    f = font("bold", 36)
    sep = " ／ "
    y, line = 1300, ""
    for t in techs:
        cand = (line + sep + t) if line else t
        if d.textlength(cand, font=f) > 840 and line:
            d.text((72, y), line, font=f, fill=IVORY)
            y += 58
            line = t
        else:
            line = cand
    d.text((72, y), line, font=f, fill=IVORY)
    lg = logo(96, white=True)
    lg.putalpha(lg.getchannel("A").point(lambda a: int(a * 0.85)))
    im.alpha_composite(lg, (W - 72 - 96 - 60, 300 - 6))
    im.save(path)


def choreo_cover(path: Path, src: Path, t: float, no: int, techs: list[str]):
    """プロフィールの一覧（中央3:4）で読める表紙。"""
    im = frame_at(src, t).convert("RGBA")
    shade = Image.new("RGBA", (W, H), NAVY + (120,))
    im.alpha_composite(shade)
    d = ImageDraw.Draw(im)
    label(d, (120, 640), f"CHOREO #{no:02d}", fill=IVORY, size=36)
    hook = f"この{len(techs)}{'つ' if len(techs) < 10 else '個'}の技で、\n1本。"
    y = text_block(d, (116, 700), hook, fit_lines(d, hook, "black", 110, 840), IVORY, 840, line_gap=1.2)
    d.line([(120, y + 30), (240, y + 30)], fill=RED, width=6)
    text_block(d, (120, y + 70), " ／ ".join(techs), font("bold", 40), IVORY, 840, line_gap=1.5)
    im.convert("RGB").save(path, quality=90)


def build_choreo(sample=False):
    items = []
    tmp = Path(tempfile.mkdtemp())
    outro = tmp / "outro.png"
    outro_png(outro)
    for no in range(1, 50):
        if sample and no > 2:
            break
        c = json.load(open(SRC_LIB / "criteria" / f"c{no:02d}.json"))
        src = SRC_ROAD / "videos" / "choreo" / f"c{no:02d}.mp4"
        end = duration(src) - 5.3  # 末尾約5秒は旧タイトル画面（個人名入り）なので切る
        techs = [t for t in c["techs"] if t not in ("トリプ", "レット")]  # トリプ・レットはリズム（技ではない）
        ov = tmp / f"c{no:02d}.png"
        choreo_overlay(ov, no, techs, int(c.get("difficulty", 3)))
        out = MEDIA / "reels" / f"choreo_{no:02d}.mp4"
        encode_with_overlay(src, ov, out, t0=0, t1=end, outro=outro, bgm_idx=no)
        cov = MEDIA / "covers" / f"choreo_{no:02d}.jpg"
        cov.parent.mkdir(parents=True, exist_ok=True)
        choreo_cover(cov, src, min(3.0, end / 2), no, techs)
        items.append({"id": f"choreo_{no:02d}", "kind": "reel", "series": "choreo", "no": no, "techs": techs,
                      "difficulty": c.get("difficulty"), "flow": c.get("flow", ""), "check": c.get("check", []),
                      "media": [f"media/reels/choreo_{no:02d}.mp4"], "cover": f"media/covers/choreo_{no:02d}.jpg"})
        print("choreo", no)
    return items


# ---------- ストーリー用カード ----------

def tip_card(path: Path, n: int, head: str, body: str, kicker: str):
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    fh, fb = font("black", 104), font("medium", 50)
    nh = len(wrap(d, head, fh, W - 176)); nb = len(wrap(d, body, fb, W - 176))
    block = 120 + nh * int(104 * 1.28) + 80 + nb * int(50 * 1.7)
    y0 = max(300, min(1500 - block, (H - block) // 2 - 100))
    end = label(d, (88, y0), f"TIP {n:02d} · {kicker.upper()}", fill=RED, size=30)
    d.line([(88, y0 + 54), (end, y0 + 54)], fill=RED, width=3)
    y = text_block(d, (84, y0 + 120), head, fit_lines(d, head, "black", 104, W - 176), NAVY, W - 176, line_gap=1.28)
    text_block(d, (88, y + 80), body, fb, NAVY, W - 176, line_gap=1.7)
    brand_footer(im, dark_bg=False)
    im.save(path, quality=92)


def cta_card(path: Path, head: str, sub: str, plans):
    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im)
    lg = logo(150, white=True)
    im.paste(lg, (88, 300), lg)
    y = text_block(d, (84, 500), head, fit_lines(d, head, "black", 100, W - 176), IVORY, W - 176, line_gap=1.25)
    y = text_block(d, (88, y + 30), sub, font("medium", 42), IVORY, W - 176, line_gap=1.6) + 50
    for name, price, note in plans:
        y = price_row(d, 88, W - 88, y, name, price, note)
    d.line([(88, y), (W - 88, y)], fill=MUTED, width=2)
    t = "退会はLINEで「退会希望」と送るだけ（10日締め）。\nくわしくはプロフィールのリンクから"
    text_block(d, (88, max(y + 40, 1480)), t, font("bold", 36), IVORY, W - 176, line_gap=1.5)
    im.save(path, quality=92)


def build_cards(plans):
    items = []
    tips = yaml.safe_load(open(CONTENT / "tips.yaml"))
    for i, t in enumerate(tips, 1):
        p = MEDIA / "stories" / f"tip_{i:02d}.jpg"
        p.parent.mkdir(parents=True, exist_ok=True)
        tip_card(p, i, t["head"], t["body"], t.get("kicker", "double dutch"))
        items.append({"id": f"tip_{i:02d}", "kind": "story", "series": "tip", "media": [str(p.relative_to(ROOT))]})
    ctas = yaml.safe_load(open(CONTENT / "cta.yaml"))
    for i, c in enumerate(ctas, 1):
        p = MEDIA / "stories" / f"cta_{i:02d}.jpg"
        cta_card(p, c["head"], c["sub"], plans)
        items.append({"id": f"cta_{i:02d}", "kind": "story", "series": "cta", "media": [str(p.relative_to(ROOT))]})
    print("cards", len(items))
    return items


# ---------- カルーセル（4:5） ----------

CW, CH = 1080, 1350


def cover_photo(im, video: str, t: float, ph=880):
    """表紙の上側に、技の動画の1コマ（上のカメラ）を敷く。下は紺へなじませて文字が読めるようにする。"""
    fr = frame_at(SRC_ROAD / video, t)  # 1080x1920。上 0〜790 が上のカメラ、その下は文字の黒帯
    top = fr.crop((0, 0, CW, 790))
    top = top.resize((int(CW * ph / 790), ph), Image.LANCZOS)
    x0 = (top.width - CW) // 2
    top = top.crop((x0, 0, x0 + CW, ph)).convert("RGBA")
    gradient(top, True, 260, 150)  # ロゴの下を少し暗く
    fade = Image.new("L", (1, ph))
    for y in range(ph):
        fade.putpixel((0, y), int(255 * min(1.0, max(0.0, (y - (ph - 380)) / 380)) ** 1.2))
    shade = Image.new("RGBA", (CW, ph), NAVY + (0,))
    shade.putalpha(fade.resize((CW, ph)))
    top.alpha_composite(shade)
    im.paste(top.convert("RGB"), (0, 0))


def slide_cover(path, kicker, title, n_total, photo=None):
    im = Image.new("RGB", (CW, CH), NAVY)
    if photo:
        cover_photo(im, photo["video"], float(photo.get("t", 2.0)))
    d = ImageDraw.Draw(im)
    lg = logo(140, white=True)
    im.paste(lg, (88, 88), lg)
    fh = fit_lines(d, title, "black", 112, CW - 176)
    lines = wrap(d, title, fh, CW - 176)
    y = CH - 300 - len(lines) * int(fh.size * 1.28)
    label(d, (88, y - 70), kicker.upper(), fill=MUTED, size=28)
    text_block(d, (84, y), title, fh, IVORY, CW - 176, line_gap=1.28)
    d.line([(88, CH - 200), (200, CH - 200)], fill=RED, width=5)
    d.text((88, CH - 170), "世界一のダブルダッチチーム HARIBOW の練習", font=font("medium", 30), fill=MUTED)
    im.save(path, quality=92)


def slide_body(path, i, total, head, body, big=None):
    im = Image.new("RGB", (CW, CH), PAPER)
    d = ImageDraw.Draw(im)
    label(d, (88, 96), f"{i:02d} / {total:02d}", fill=RED, size=28)
    fh, fb = font("black", 84), font("medium", 46)
    nh = len(wrap(d, head, fh, CW - 176)); nb = len(wrap(d, body, fb, CW - 176))
    block = (220 if big else 0) + nh * int(84 * 1.3) + 60 + nb * int(46 * 1.75)
    y = max(200, (CH - block) // 2)
    if big:
        d.text((80, y - 20), big, font=font("latin", 170), fill=RED)
        y += 220
    y = text_block(d, (84, y), head, fit_lines(d, head, "black", 84, CW - 176), NAVY, CW - 176, line_gap=1.3)
    text_block(d, (88, y + 60), body, fb, NAVY, CW - 176, line_gap=1.75)
    label(d, (88, CH - 100), BRAND.upper(), fill=MUTED, size=22)
    im.save(path, quality=92)


def slide_summary(path, i, total, head, items):
    """保存して練習の前に見返す用の1枚（チェックリスト）。"""
    im = Image.new("RGB", (CW, CH), PAPER)
    d = ImageDraw.Draw(im)
    label(d, (88, 96), f"{i:02d} / {total:02d}", fill=RED, size=28)
    fi = fit_lines(d, "\n".join(items), "bold", 44, CW - 176 - 76, min_size=34)  # 1項目＝1行に収める
    fh = fit_lines(d, head, "black", 72, CW - 176)
    nh = len(head.split("\n"))
    block = 80 + nh * int(fh.size * 1.3) + 60 + len(items) * (int(fi.size * 1.3) + 40)
    y = max(190, (CH - block) // 2)
    end = label(d, (88, y), "SAVE", fill=RED, size=28)
    d.text((end + 24, y - 6), "練習の前に見返す", font=font("bold", 30), fill=RED)
    d.line([(88, y + 50), (end + 24 + d.textlength("練習の前に見返す", font=font("bold", 30)), y + 50)], fill=RED, width=3)
    y = text_block(d, (84, y + 80), head, fh, NAVY, CW - 176, line_gap=1.3) + 60
    box = int(fi.size * 0.9)
    for t in items:
        d.rectangle([88, y + int(fi.size * 0.2), 88 + box, y + int(fi.size * 0.2) + box], outline=NAVY, width=4)
        d.text((88 + 76, y), t, font=fi, fill=NAVY)
        y += int(fi.size * 1.3) + 40
    label(d, (88, CH - 100), BRAND.upper(), fill=MUTED, size=22)
    im.save(path, quality=92)


def slide_end(path, plans):
    im = Image.new("RGB", (CW, CH), NAVY)
    d = ImageDraw.Draw(im)
    lg = logo(140, white=True)
    im.paste(lg, (88, 88), lg)
    y = text_block(d, (84, 340), "ダブルダッチを、\n1つずつ。", font("black", 84), IVORY, CW - 176, line_gap=1.25) + 40
    for name, price, note in plans:
        y = price_row(d, 88, CW - 88, y, name, price, note, name_size=40, price_size=54, note_size=28)
    d.line([(88, y), (CW - 88, y)], fill=MUTED, width=2)
    text_block(d, (88, y + 36), "退会はLINEで「退会希望」と送るだけ（10日締め）。\nくわしくはプロフィールのリンクから", font("bold", 34), IVORY, CW - 176,
               line_gap=1.55)
    im.save(path, quality=92)


def build_carousels(plans, sample=False):
    items = []
    decks = yaml.safe_load(open(CONTENT / "carousels.yaml"))
    for k, deck in enumerate(decks, 1):
        if sample and k > 1:
            break
        slug = deck["slug"]
        outdir = MEDIA / "carousels" / slug
        outdir.mkdir(parents=True, exist_ok=True)
        for old in outdir.glob("*.jpg"):
            old.unlink()
        slides = deck["slides"]
        summ = deck.get("summary")  # 任意：最後に保存用のまとめを1枚
        total = len(slides) + 2 + (1 if summ else 0)
        paths = []
        p = outdir / "01.jpg"
        slide_cover(p, deck.get("kicker", "for beginners"), deck["title"], total, deck.get("cover_photo"))
        paths.append(p)
        for i, s in enumerate(slides, 2):
            p = outdir / f"{i:02d}.jpg"
            slide_body(p, i, total, s["head"], s["body"], s.get("big"))
            paths.append(p)
        if summ:
            p = outdir / f"{total - 1:02d}.jpg"
            slide_summary(p, total - 1, total, summ["head"], summ["items"])
            paths.append(p)
        p = outdir / f"{total:02d}.jpg"
        slide_end(p, plans)
        paths.append(p)
        items.append({"id": f"deck_{slug}", "kind": "carousel", "series": "deck", "title": deck["title"],
                      "caption": deck["caption"], "media": [str(x.relative_to(ROOT)) for x in paths]})
        print("deck", slug, total)
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--sample", action="store_true")
    a = ap.parse_args()
    plans = yaml.safe_load(open(CONTENT / "plans.yaml"))["plans"]
    plans = [(p["name"], p["price"], p["note"]) for p in plans]
    man_path = CONTENT / "manifest.json"
    man = json.load(open(man_path)) if man_path.exists() else {}
    if a.only in (None, "dict"):
        man["tech"] = build_dict(a.sample)
    if a.only in (None, "choreo"):
        man["choreo"] = build_choreo(a.sample)
    if a.only in (None, "cards"):
        man["cards"] = build_cards(plans)
    if a.only in (None, "carousel"):
        man["decks"] = build_carousels(plans, a.sample)
    if not a.sample:
        json.dump(man, open(man_path, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()

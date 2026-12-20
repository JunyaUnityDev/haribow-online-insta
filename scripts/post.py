"""GitHub Actions から呼ぶ自動投稿（標準ライブラリだけで動く）。

  python scripts/post.py auto    # 予約実行（毎時）。時刻を見て、出すべきものだけ出す
  python scripts/post.py story   # 今日のストーリーを今すぐ（手動）
  python scripts/post.py feed    # 直近のフィードの日の分を今すぐ（手動）
  python scripts/post.py plan 14 # 今日から14日分の予定を表示（投稿しない）

何を出すかは日付だけで決まる（キュー補充不要・素材が一巡したら最初に戻る）。
二重投稿防止に state/posted.json を残し、Actions がコミットして戻す。
止めたい時は、リポの Variables に IG_PAUSED=true を入れる（または PAUSED ファイルを置く）。
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = "https://junyaunitydev.github.io/haribow-online-insta/"
API = "https://graph.facebook.com/v26.0"
IG_ID = os.environ.get("IG_USER_ID", "17841476268570206")
JST = dt.timezone(dt.timedelta(hours=9))
START = dt.date(2026, 12, 2)  # 運用開始日（ここから数えて素材を順番に回す）
# フィードの数え始め。12/2〜12/7の分はGitHubの予約遅れで1本も出なかったので、最初の1本目から出し直す
FEED_START = dt.date(2026, 12, 9)
# 予約の時刻（JST）。GitHubの予約は数時間〜半日遅れるので、毎時動かして「過ぎていたら出す」
STORY_HOUR, FEED_HOUR = 12, 19
QUIET = range(0, 8)  # 夜中〜朝は出さない（取りこぼしは朝8時以降に出す）

TAGS_BASE = "#ダブルダッチ #doubledutch #HARIBOW #縄跳び #jumprope"
TAGS_KIDS = "#ダブルダッチ練習 #習い事 #なわとび"
TAGS_ADULT = "#大学生 #サークル #新しい趣味 #はじめての習い事"

# ストーリー：曜日ごとの種類（月=0）。カードは毎日1本。
STORY_WEEK = ["tip", "tech", "tip", "cta", "choreo", "tip", "cta"]
# フィード：月=コレオのリール、水=カルーセル、金=技のリール
FEED_DAYS = {0: "choreo", 2: "deck", 4: "tech"}
# カルーセルの順番：最初はすでに跳んでいる子・親に刺さる実用ネタから
DECK_ORDER = ["first-three", "when-you-trip", "fill-the-space", "how-it-works", "anchor-snappy", "arms-shape",
              "what-is-dd", "tome-hane-harai", "rhythm-names", "multiply"]


def manifest():
    return json.load(open(ROOT / "content" / "manifest.json"))


def count_days(day: dt.date, pred, start: dt.date = START) -> int:
    """start から day の前日までに pred を満たす日が何日あったか。"""
    n, d = 0, start
    while d < day:
        if pred(d):
            n += 1
        d += dt.timedelta(days=1)
    return n


# ---------- 週1の振り返りで変わる設定（state/tuning.json・scripts/review.py が書く） ----------
KINDS_STORY = {"tip", "tech", "cta", "choreo"}
KINDS_FEED = {"choreo", "deck", "tech"}


def tuning():
    """振り返りで決めた設定を読む。壊れていたら・範囲外なら、その項目は既定のまま。"""
    t = {"story_week": STORY_WEEK, "feed_days": FEED_DAYS, "deck_order": DECK_ORDER,
         "story_hour": STORY_HOUR, "feed_hour": FEED_HOUR, "skip": []}
    p = ROOT / "state" / "tuning.json"
    if not p.exists():
        return t
    try:
        j = json.load(open(p))
    except Exception:
        return t
    sw = j.get("story_week")
    if isinstance(sw, list) and len(sw) == 7 and all(k in KINDS_STORY for k in sw):
        t["story_week"] = sw
    fd = j.get("feed_days")
    if isinstance(fd, dict) and 2 <= len(fd) <= 5 and all(str(k).isdigit() and 0 <= int(k) <= 6 and v in KINDS_FEED for k, v in fd.items()):
        t["feed_days"] = {int(k): v for k, v in fd.items()}
    if isinstance(j.get("deck_order"), list):
        t["deck_order"] = [str(x) for x in j["deck_order"]]
    for k, lo, hi in (("story_hour", 8, 22), ("feed_hour", 8, 22)):
        if isinstance(j.get(k), int) and lo <= j[k] <= hi:
            t[k] = j[k]
    if isinstance(j.get("skip"), list):
        t["skip"] = [str(x) for x in j["skip"]][:40]
    return t


T = tuning()


def _done(state, mode, kind, day):
    """day より前に、その種類を何本出したか（posted.json から数える）"""
    return sum(1 for k, v in state.items()
               if k.endswith("_" + mode) and k[:10] < day.isoformat() and v.get("kind") == kind)


def _pool(pool):
    keep = [x for x in pool if x["id"] not in T["skip"]]
    return keep or pool   # 全部 skip されていたら元のまま


def pick_story(day: dt.date, man, state=None):
    kind = T["story_week"][day.weekday()]
    idx = _done(state or {}, "story", kind, day)
    pool = _pool({"tip": [c for c in man["cards"] if c["series"] == "tip"],
                  "cta": [c for c in man["cards"] if c["series"] == "cta"],
                  "tech": man["tech"], "choreo": man["choreo"]}[kind])
    # 同じ週のフィードと被らないよう、動画ストーリーは半周ずらす
    if kind in ("tech", "choreo"):
        idx += len(pool) // 2
    return kind, pool[idx % len(pool)]


def pick_feed(day: dt.date, man, state=None):
    kind = T["feed_days"].get(day.weekday())
    if not kind:
        return None, None
    idx = _done(state or {}, "feed", kind, day)
    if kind == "deck":
        decks = {x["id"]: x for x in man["decks"]}
        order = [decks["deck_" + s] for s in T["deck_order"] if "deck_" + s in decks]
        order += [x for x in man["decks"] if x not in order]
        order = _pool(order)
        return kind, order[idx % len(order)]
    pool = _pool(man[kind])
    return kind, pool[idx % len(pool)]


def caption(kind, item, day: dt.date) -> str:
    tags = TAGS_BASE + "\n" + (TAGS_KIDS if day.toordinal() % 2 else TAGS_ADULT)
    if kind == "deck":
        cap = item["caption"].rstrip()
        if "プロフィールのリンク" not in cap:
            cap += "\n技を1つずつ。月2,000円（税込）から。くわしくはプロフィールのリンクから"
        return cap + "\n\n" + tags
    if kind == "tech":
        lines = [f"{item['name']}", "", item["desc"].replace("“", "「").replace("”", "」")]
        if item.get("tip"):
            lines += ["", "コツ：" + item["tip"]]
        if item.get("road"):
            lines += ["", "HARIBOWのロードマップに入っています。"]
        lines += ["", "保存して、練習のときに見返してください。", "", "HARIBOW Online School",
                  "技を1つずつ。月2,000円（税込）から。くわしくはプロフィールのリンクから"]
        return "\n".join(lines) + "\n\n" + tags
    if kind == "choreo":
        techs = " ／ ".join(item["techs"])
        n = len(item["techs"])
        lines = [f"CHOREO #{item['no']:02d}", "", f"この{n}{'つ' if n < 10 else '個'}の技で、1本。", techs, ""]
        chk = item.get("check") or []
        if chk:
            lines += ["見るポイント"] + [f"・{c}" for c in chk[:3]] + [""]
        lines += ["ロードマップで技を1つずつ覚えると、こういう振付が跳べるようになります。", "",
                  "HARIBOW Online School", "月2,000円（税込）から。くわしくはプロフィールのリンクから"]
        return "\n".join(lines) + "\n\n" + tags
    return ""


# ---------- Graph API ----------

def call(method, path, _tries=3, **params):
    """Graph API。一時的な失敗（5xx・処理待ち・素材取得の一時エラー）は指数バックオフで3回まで再試行。"""
    for i in range(_tries):
        try:
            return _call_once(method, path, **params)
        except RuntimeError as e:
            msg = str(e)
            transient = any(k in msg for k in ("Graph API 5", '"code":2,', '"code": 2,', "9007", "2207", "temporarily", "timed out"))
            if i == _tries - 1 or not transient:
                raise
            time.sleep(8 * (2 ** i))


def _call_once(method, path, **params):
    token = os.environ["IG_TOKEN"]
    url = f"{API}/{path}"
    data = None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:500]
        raise RuntimeError(f"Graph API {e.code}: {body}")


def wait_ready(cid, timeout=600):
    end = time.time() + timeout
    while time.time() < end:
        st = call("GET", cid, fields="status_code,status")
        if st.get("status_code") == "FINISHED":
            return
        if st.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"media processing failed: {st}")
        time.sleep(6)
    raise RuntimeError("media processing timeout")


_ON_PUBLISHED = None  # main() が設定：公開できた瞬間に記録を残す（後続の失敗で二重投稿にならないように）


def publish(cid):
    wait_ready(cid)
    res = call("POST", f"{IG_ID}/media_publish", creation_id=cid, _tries=1)  # 公開は再試行しない（二重投稿防止）
    if _ON_PUBLISHED:
        _ON_PUBLISHED(res["id"])
    try:
        return call("GET", res["id"], fields="id,permalink,media_type,timestamp")
    except Exception:
        return {"id": res["id"]}


def url(p):
    return PAGES + urllib.parse.quote(p)


def post_story(item):
    m = item["media"][0]
    if m.endswith(".mp4"):
        c = call("POST", f"{IG_ID}/media", media_type="STORIES", video_url=url(m))
    else:
        c = call("POST", f"{IG_ID}/media", media_type="STORIES", image_url=url(m))
    return publish(c["id"])


def post_feed(kind, item, cap):
    if kind == "deck":
        kids = []
        for m in item["media"]:
            ch = call("POST", f"{IG_ID}/media", image_url=url(m), is_carousel_item="true")
            wait_ready(ch["id"])
            kids.append(ch["id"])
        c = call("POST", f"{IG_ID}/media", media_type="CAROUSEL", children=",".join(kids), caption=cap)
        return publish(c["id"])
    p = dict(media_type="REELS", video_url=url(item["media"][0]), caption=cap, share_to_feed="true")
    if item.get("cover"):
        p["cover_url"] = url(item["cover"])
    elif item.get("thumb_offset"):
        p["thumb_offset"] = str(item["thumb_offset"])
    c = call("POST", f"{IG_ID}/media", **p)
    return publish(c["id"])


def main():
    mode = sys.argv[1]
    man = manifest()
    today = dt.datetime.now(JST).date()
    if mode == "check":  # 鍵が使えるかだけ確かめる（投稿しない）
        print(call("GET", IG_ID, fields="username,media_count"))
        return
    if mode == "plan":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 14
        sp = ROOT / "state" / "posted.json"
        sim = json.load(open(sp)) if sp.exists() else {}
        for k in range(n):
            d = today + dt.timedelta(days=k)
            sk, si = pick_story(d, man, sim)
            fk, fi = pick_feed(d, man, sim)
            sim.setdefault(f"{d.isoformat()}_story", {"id": si["id"], "kind": sk})
            if fi:
                sim.setdefault(f"{d.isoformat()}_feed", {"id": fi["id"], "kind": fk})
            print(d, "story:", sk, si["id"], "| feed:", (fk + " " + fi["id"]) if fi else "-")
        return
    if os.environ.get("IG_PAUSED", "").lower() == "true" or (ROOT / "PAUSED").exists():
        print("paused")
        return
    if today < START:
        print("before start", START)
        return
    state_p = ROOT / "state" / "posted.json"
    state = json.load(open(state_p)) if state_p.exists() else {}
    now = dt.datetime.now(JST)

    def feed_day(include_today: bool):
        """出すべきフィードの日。今日（19時を過ぎていれば）→ だめなら前日・前々日の取りこぼし。"""
        for back in range(3):
            d = today - dt.timedelta(days=back)
            if back == 0 and not include_today:
                continue
            if d >= FEED_START and T["feed_days"].get(d.weekday()):
                return d
        return None

    jobs = []
    if mode == "story":
        jobs = [("story", today)]
    elif mode == "feed":
        d = feed_day(True)
        jobs = [("feed", d)] if d else []
    elif mode == "auto":
        if now.hour in QUIET:
            print("quiet hours", now.isoformat())
            return
        if now.hour >= T["story_hour"]:
            jobs.append(("story", today))
        d = feed_day(now.hour >= T["feed_hour"])
        if d:
            jobs.append(("feed", d))
    for m, day in jobs:
        post_one(m, day, man, state, state_p)
    if not jobs:
        print("nothing due", now.isoformat())


def post_one(mode, day, man, state, state_p):
    key = f"{day.isoformat()}_{mode}"
    if key in state:
        print("already posted", key)
        return
    if mode == "story":
        kind, item = pick_story(day, man, state)
    else:
        kind, item = pick_feed(day, man, state)
        if not item:
            print("no feed", day)
            return

    def save(media_id, permalink=None):
        state[key] = {"id": item["id"], "kind": kind, "permalink": permalink, "media_id": media_id}
        state_p.parent.mkdir(exist_ok=True)
        json.dump(state, open(state_p, "w"), ensure_ascii=False, indent=1)

    global _ON_PUBLISHED
    _ON_PUBLISHED = lambda mid: save(mid)
    res = post_story(item) if mode == "story" else post_feed(kind, item, caption(kind, item, day))
    save(res.get("id"), res.get("permalink"))
    print("posted", key, state[key])

if __name__ == "__main__":
    main()

"""インスタの反応を記録して、週1回ふり返り、次の週の出し方を直す（2026/12/21 JUNYA「定期的に反応をチェックして反省して改善して」）。

  python scripts/review.py snapshot   # 毎日：フォロワー数と各投稿の反応を state/metrics.json に足す
  python scripts/review.py weekly     # 毎週月曜：Claude がふり返り → state/tuning.json を直す → reports/ に記録
  python scripts/review.py weekly --dry  # 書き換えずに結果だけ表示

直せるのは「何をいつ出すか」だけ（曜日ごとの種類・カルーセルの順番・出さない素材・投稿時刻）。
文面や素材そのものは変えない（変えたい案は reports/ に「素材の改善案」として残し、Claude Code が作り直す）。
数字が少ないうちに振り回さないよう、1週に変えるのは2つまで。前の週の変更の結果を必ず確かめてから次を決める。
"""
import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import post  # noqa: E402  素材の一覧・既定の設定を共有する

API = post.API
IG_ID = post.IG_ID
JST = post.JST
METRICS = ROOT / "state" / "metrics.json"
TUNING = ROOT / "state" / "tuning.json"
REPORTS = ROOT / "reports"
MODEL = "claude-opus-5-5"


def get(path, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    url = f"{API}/{path}?" + urllib.parse.urlencode(params)
    try:
        return json.load(urllib.request.urlopen(url, timeout=60))
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode()[:300]}


def media_insights(mid, kind):
    """リーチ・再生・保存・シェア。権限が無い間は空（いいね・コメントだけで見る）"""
    metrics = "reach,saved,shares,total_interactions" + (",views" if kind != "deck" else "")
    r = get(f"{mid}/insights", metric=metrics)
    if "error" in r:
        return {}
    return {x["name"]: (x.get("values") or [{}])[0].get("value", x.get("total_value", {}).get("value")) for x in r.get("data", [])}


def snapshot():
    today = dt.datetime.now(JST).date().isoformat()
    posted = json.load(open(ROOT / "state" / "posted.json"))
    m = json.load(open(METRICS)) if METRICS.exists() else {}
    prof = get(IG_ID, fields="followers_count,media_count")
    day = {"followers": prof.get("followers_count"), "media": {}, "stories": {}}
    by_mid = {v["media_id"]: (k, v) for k, v in posted.items() if v.get("media_id")}
    res = get(f"{IG_ID}/media", fields="id,timestamp,media_type,like_count,comments_count", limit=60)
    for x in res.get("data", []):
        if x["id"] not in by_mid:
            continue
        key, v = by_mid[x["id"]]
        rec = {"key": key, "kind": v["kind"], "id": v["id"], "likes": x.get("like_count"), "comments": x.get("comments_count")}
        rec.update(media_insights(x["id"], v["kind"]))
        day["media"][x["id"]] = rec
    # ストーリーは24時間で消える。出ている間に数字を取る（権限が無い間は取れない）
    st = get(f"{IG_ID}/stories", fields="id,timestamp")
    for x in st.get("data", []):
        if x["id"] in by_mid:
            key, v = by_mid[x["id"]]
            ins = get(f"{x['id']}/insights", metric="reach,replies,navigation,shares")
            if "error" not in ins:
                day["stories"][x["id"]] = {"key": key, "kind": v["kind"], "id": v["id"],
                                           **{y["name"]: (y.get("values") or [{}])[0].get("value") for y in ins.get("data", [])}}
    day["insights_ok"] = any("reach" in r for r in day["media"].values())
    m[today] = day
    METRICS.parent.mkdir(exist_ok=True)
    json.dump(m, open(METRICS, "w"), ensure_ascii=False, indent=1)
    print("snapshot", today, "followers", day["followers"], "media", len(day["media"]), "insights", day["insights_ok"])


def table():
    """投稿ごとの最新の数字（＋フォロワーの推移）を、Claude に渡す表にする"""
    m = json.load(open(METRICS)) if METRICS.exists() else {}
    days = sorted(m)
    latest = {}
    for d in days:
        for mid, r in m[d]["media"].items():
            latest[mid] = dict(r, measured=d)
    rows = []
    for mid, r in sorted(latest.items(), key=lambda x: x[1]["key"]):
        d = dt.date.fromisoformat(r["key"][:10])
        extra = " ".join(f"{k}={r[k]}" for k in ("reach", "views", "saved", "shares") if r.get(k) is not None)
        rows.append(f"{r['key'][:10]}({'月火水木金土日'[d.weekday()]}) {r['kind']:6} {r['id']:28} いいね{r['likes']} コメント{r['comments']} {extra} （{r['measured']}時点）")
    fol = [f"{d} {m[d]['followers']}" for d in days[-21:]]
    stories = []
    for d in days[-14:]:
        for r in m[d].get("stories", {}).values():
            stories.append(f"{r['key'][:10]} {r['kind']} {r['id']} " + " ".join(f"{k}={v}" for k, v in r.items() if k not in ("key", "kind", "id")))
    ok = any(m[d].get("insights_ok") for d in days[-3:]) if days else False
    return rows, fol, stories, ok


SYSTEM = """あなたはHARIBOW（ダブルダッチのオンラインスクール HARIBOW Online School）のインスタ運用担当です。
アカウント @haribow__academy_online は集客用。教材はweb、インスタは「チラ見せ・宣伝・記事告知」だけ。主語は常にHARIBOW（個人を売りにしない）。
投稿は全自動で、あなたが決められるのは「何をいつ出すか」だけです。毎週、先週の結果を見て、反省し、次の週の出し方を少しだけ直します。

# 決められること（state/tuning.json）
- story_week: 月〜日のストーリーの種類 7つ（tip=コツの画像 / tech=技の動画 / cta=料金・案内の画像 / choreo=コレオの動画）
- feed_days: フィードを出す曜日と種類 {"0":"choreo",...}（0=月…6=日、2〜5日。種類は choreo=コレオのリール / deck=カルーセル / tech=技のリール）
- deck_order: カルーセルを出す順番（id から "deck_" を除いたもの）
- story_hour / feed_hour: 投稿する時刻（8〜22）
- skip: しばらく出さない素材の id（反応が明らかに悪いもの。乱発しない）

# 守ること
- 1週に変えるのは最大2つ。何を変えたか・なぜか・来週どの数字で確かめるかを必ず書く
- 先週の変更の結果を、まず確かめる（良かった／悪かった／まだ分からない）。分からない時は戻さず、もう1週見る
- 本数が少ないうちは「たまたま」が大きい。1本だけの差で決めない。迷ったら変えない（changes を空にしてよい）
- フィードは週3本以上を保つ。3種類どれも2週に1回以上は出す（偏りすぎない）
- いいねだけで決めない。カルーセルは保存されてこそ価値がある。保存・リーチが無い時はそれを断ったうえで判断する
- 文面や素材そのものは変えられない。素材を直したい案は material_ideas に書く（人が作り直す）
- 誇張・AIっぽい言葉は使わない。です・ます調の平易な日本語

# 返し方（JSONだけ）
{"check_last": "先週の変更の結果（無ければ「先週の変更なし」）",
 "reflection": "今週の反省（何が良くて何が弱かったか、数字を挙げて3〜5文）",
 "changes": {決められることのうち変えるものだけ。無ければ {}},
 "why": "変える理由（変えないならその理由）",
 "watch": "来週どの数字で確かめるか",
 "material_ideas": ["素材そのものの改善案（0〜3個）"]}
"""


def weekly(dry=False):
    import anthropic  # Actions で pip install anthropic する

    rows, fol, stories, ok = table()
    cur = post.tuning()
    cur_view = {"story_week": cur["story_week"], "feed_days": {str(k): v for k, v in cur["feed_days"].items()},
                "deck_order": cur["deck_order"], "story_hour": cur["story_hour"], "feed_hour": cur["feed_hour"], "skip": cur["skip"]}
    man = post.manifest()
    ids = {k: [x["id"] for x in man[k]] for k in ("tech", "choreo", "decks")}
    ids["cards"] = [x["id"] for x in man["cards"]]
    past = sorted(REPORTS.glob("*.md"))[-3:] if REPORTS.exists() else []
    user = "\n\n".join([
        "# 今の設定\n" + json.dumps(cur_view, ensure_ascii=False),
        "# 素材のid一覧\n" + json.dumps(ids, ensure_ascii=False),
        "# フィードの反応（投稿ごと・最新）\n" + ("\n".join(rows) or "まだ無い"),
        "# フォロワー数の推移\n" + ("\n".join(fol) or "まだ無い"),
        "# ストーリーの反応\n" + ("\n".join(stories) if stories else "取れていない（権限が無い／まだ無い）"),
        "# リーチ・保存などの詳しい数字\n" + ("取れている" if ok else "まだ取れない（いいね・コメント・フォロワー数だけで判断する）"),
        "# 過去のふり返り（新しい3回分）\n" + ("\n\n".join(p.read_text()[:2500] for p in past) if past else "初回"),
    ])
    client = anthropic.Anthropic()
    msg = client.messages.create(model=MODEL, max_tokens=16000, thinking={"type": "adaptive"},
                                 system=SYSTEM, messages=[{"role": "user", "content": user}])
    if msg.stop_reason == "refusal":
        raise SystemExit("Claude refusal")
    text = "".join(b.text for b in msg.content if b.type == "text")
    j = json.loads(text[text.index("{"): text.rindex("}") + 1])

    changes = j.get("changes") or {}
    allowed = {"story_week", "feed_days", "deck_order", "story_hour", "feed_hour", "skip"}
    changes = {k: v for k, v in changes.items() if k in allowed}
    if len(changes) > 2:
        changes = dict(list(changes.items())[:2])
    new = dict(cur_view, **changes)
    # post.tuning() と同じ検査を通す：通らない項目は捨てる
    checked = _validate(new)
    rejected = [k for k in changes if json.dumps(checked.get(k), sort_keys=True) != json.dumps(new.get(k), sort_keys=True)]
    if len(checked["feed_days"]) < 3:  # フィードは週3本以上
        rejected.append("feed_days")
        checked["feed_days"] = cur_view["feed_days"]

    today = dt.datetime.now(JST).date().isoformat()
    applied = {k: checked[k] for k in changes if k not in rejected and k in checked}
    md = [f"# インスタふり返り {today}", "",
          "## 先週の変更の結果", j.get("check_last", ""), "",
          "## 反省", j.get("reflection", ""), "",
          "## 今週変えること", ("\n".join(f"- {k}: {json.dumps(cur_view.get(k), ensure_ascii=False)} → {json.dumps(v, ensure_ascii=False)}" for k, v in applied.items()) or "- 変更なし"),
          "", "理由: " + j.get("why", ""), "",
          "## 来週確かめること", j.get("watch", ""), ""]
    if rejected:
        md += ["（決まりに合わないので見送った変更: " + ", ".join(rejected) + "）", ""]
    if j.get("material_ideas"):
        md += ["## 素材の改善案（人が作り直す）"] + [f"- {x}" for x in j["material_ideas"]] + [""]
    md += ["## 使った数字", "```", *rows, "```", "フォロワー: " + " / ".join(fol[-8:]),
           "詳しい数字（リーチ・保存）: " + ("あり" if ok else "なし（Metaの権限待ち）")]
    report = "\n".join(md)
    print(report)
    if dry:
        return
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{today}.md").write_text(report)
    if applied:
        json.dump({k: checked[k] for k in ("story_week", "feed_days", "deck_order", "story_hour", "feed_hour", "skip")},
                  open(TUNING, "w"), ensure_ascii=False, indent=1)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"report=reports/{today}.md\n")


def _validate(d):
    """post.tuning() と同じ検査（ファイルを経由せずに）"""
    p = ROOT / "state" / "tuning.json"
    backup = p.read_text() if p.exists() else None
    try:
        p.write_text(json.dumps(d, ensure_ascii=False))
        t = post.tuning()
    finally:
        if backup is None:
            p.unlink()
        else:
            p.write_text(backup)
    return {"story_week": t["story_week"], "feed_days": {str(k): v for k, v in t["feed_days"].items()},
            "deck_order": t["deck_order"], "story_hour": t["story_hour"], "feed_hour": t["feed_hour"], "skip": t["skip"]}


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "snapshot"
    if mode == "snapshot":
        snapshot()
    elif mode == "weekly":
        weekly(dry="--dry" in sys.argv)
    elif mode == "table":
        r, f, s, ok = table()
        print("\n".join(r)); print(f); print(s); print("insights", ok)

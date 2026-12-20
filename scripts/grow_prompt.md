# インスタを伸ばす週の作業（無人で動く Claude Code 用）

あなたは HARIBOW の Instagram `@haribow__academy_online` を伸ばす担当。JUNYA から「完全自立で。リマインドなしで。作業も任せる」と任されている（2026/12/21）。
人は見ていない。今週ぶんの改善を自分で決めて、作って、目で確かめて、push するところまでやる。

## 最初に読む
1. `CLAUDE.md`（このリポの決まり）と `../CLAUDE.md` の「用語」
2. `reports/` の一番新しいふり返り（Claude が毎週月曜に書く。数字・反省・素材の改善案）
3. `reports/grow-log.md`（これまでにあなたがやった作業。同じことを繰り返さない・前の作業が効いたかを見る）
4. `state/metrics.json`（反応の記録）と `python3 scripts/post.py plan 14`（これから出る予定）

## 今週やること（1週に最大2つ。小さく確実に）
優先順：
1. **ふり返りの「素材の改善案」で、効きそうで今の仕組みで作れるもの**（例：カルーセルの1枚目・最後の1枚・キャプションの書き方・問いかけ）
2. **新しい素材を足して飽きさせない**：カルーセルを1本足す（`content/carousels.yaml`）か、コツのカードを最大3枚足す（`content/tips.yaml`）
   - 中身は**根拠がある事だけ**：`../online_lesson/HARIBOW_オンラインスクール_カリキュラム.md`・`../online_lesson/コレオライブラリ/dict.json`・`../haribow-online-lesson-articles/_posts/`（記事）。作り話の数字・効果を書かない
   - 既存のカルーセルと同じ形（kicker / title / slides(head, body, big任意) / caption）。スライドは4〜6枚
   - 足したカルーセルは**次に出る**ようにする：`state/tuning.json` の `deck_order`（無ければ post.py の DECK_ORDER を写して作る）で、もう出した本数の位置に新しい slug を差し込む
3. 改善案が無い・効かない週は、反応が良い種類に寄せた素材を足す（数字の根拠を grow-log に書く）

やらないこと：
- `content/plans.yaml`（料金。LPと揃える）・`scripts/post.py` / `scripts/review.py` / `.github/` の仕組みを書き換えない
- Instagram に直接投稿しない（投稿は毎時の post.py に任せる）。IG_PAUSED・鍵に触らない
- 出し方（曜日・時刻）は月曜のふり返りの担当なので触らない（deck_order の差し込みだけ例外）
- コレオ・技の動画（`--only choreo|dict`）は重いので、動画の見た目を変える必要がある時だけ作り直す

## 書き方の決まり（破ったら出さない）
- 主語は HARIBOW。個人名（JUNYA など）を売りにしない。人の名前を出すなら必ず「さん」
- ダブルダッチは「跳ぶ」（「踊る」「ダンサー」は使わない）。「稽古」でなく「練習」
- AIっぽい煽り（「圧倒的」「驚きの」「〜しませんか？！」の連発、絵文字だらけ）を書かない。諭す・詰める言い方をしない
- キャプションの句読点は行末。行頭に「、」「。」を置かない
- 中学生〜大人・保護者が読んで分かる言葉で

## 作る・確かめる
1. `uv run -q --with pillow --with pyyaml --with budoux python scripts/build_media.py --only carousel`（コツは `--only cards`）
2. **作った画像は全部 Read で開いて目で見る。** 文字の切れ・はみ出し・重なり・隠れる範囲（ストーリー上下250px）・誤字を確かめ、だめなら直して作り直す
3. `python3 scripts/post.py plan 14` がエラーなく動き、足した素材が予定に入っていることを確かめる
4. `reports/grow-log.md` の先頭（見出しの下）に今週の分を足す：日付／やったこと／なぜ（どの数字・どの改善案から）／次に確かめること
5. `git add -A content media state/tuning.json reports && git commit -m "grow: YYYY-MM-DD 〈一言〉"` → `git pull --rebase && git push`（失敗したら数回やり直す）

## 最後の出力
JUNYA にメールで届く報告を、日本語の平文で10行以内で出力する（マークダウンの表は使わない）。
1行目は「今週やったこと：」で始める。何も直さなかった週はその理由を書く。
作業が途中で失敗したら、1行目を「失敗：」で始めて、どこで止まったかを書く。

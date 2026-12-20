# haribow-online-insta — Instagram 集客の自動投稿

`@haribow__academy_online`（HARIBOW Online School）を集客アカウントとして完全自動で回す。
方針（JUNYA 2026/11/30）：教材はwebに集め、インスタはチラ見せ・宣伝・記事告知だけ。**主語は常にHARIBOW。個人（JUNYA等）を売りにしない。** ダサくしない。

## 動き
- **ストーリー 毎日 12時以降**／**フィード 月水金 19時以降**（JST）。GitHubの予約は数時間〜半日遅れる（12/2〜9はフィードが全部抜けた）ので、**毎時動かして `post.py auto` が時刻を見て未投稿なら出す**。0〜8時は出さない。フィードの取りこぼしは翌朝8時以降に出す（2日前まで）
- 何を出すかは `scripts/post.py` の `STORY_WEEK` / `FEED_DAYS` / `DECK_ORDER`（＋週のふり返りが書く `state/tuning.json`）で決まる。素材が一巡したら最初に戻る＝補充不要
  - ストーリー：月=コツ／火=技の動画／水=コツ／木=案内（料金）／金=コレオの動画／土=コツ／日=案内
  - フィード：月=コレオのリール（49本）／水=カルーセル（10本）／金=技のリール（14本）
- 二重投稿防止：`state/posted.json`（Actions がコミット）
- 失敗したら GitHub Issue が立つ（JUNYA にメール）
- **止める**：リポの Settings → Variables に `IG_PAUSED=true`
- 予定を見る：`python3 scripts/post.py plan 14`

## 反応のふり返り（2026/12/21〜 JUNYA「定期的に反応をチェックして反省して改善して」）
- `.github/workflows/review.yml`：**毎日22時ごろ**に反応を記録（`state/metrics.json`）、**毎週月曜10時ごろ**に Claude がふり返り → `state/tuning.json` を直す → `reports/日付.md` に記録し、Issue（作ってすぐ閉じる）でJUNYAにメール
- 直すのは「何をいつ出すか」だけ（曜日ごとの種類・カルーセル順・出さない素材・時刻）。1週に2つまで。フィードは週3本以上。文面・素材は変えず「素材の改善案」として reports に残す → Claude Code が作り直す
- post.py は `state/tuning.json` があればそれを使う（検査に通らない項目は既定値）。何本目かは posted.json の実績で数える
- 鍵：`ANTHROPIC_API_KEY`（GitHub Secrets）。無い間は記録だけしてふり返りは飛ばす
- 試す：Actions → instagram-review → Run workflow（mode=dry で書き換えずに結果だけ）

## 素材を自分で良くする・足す（2026/12/21〜 JUNYA「インスタも伸ばしていこう。完全自立で。リマインドなくても。作業も任せる」）
- **このMacの launchd** `~/Library/LaunchAgents/com.haribow.insta-grow.plist` → `scripts/grow.sh`（10〜21時の毎時15分。週1回だけ本番）
- 月曜のふり返り（reports/）が来たら、無人の Claude Code が `scripts/grow_prompt.md` に沿って：改善案の実装 or カルーセル1本／コツ最大3枚の追加 → 画像を目で確認 → push。新しいカルーセルは deck_order に差し込んで次に出す
- やったことは `reports/grow-log.md`。報告は Issue（すぐ閉じる）でメール。失敗は1日1通・週4回失敗でその週は休む
- 触らない物：plans.yaml（料金）・post.py / review.py / .github・曜日と時刻（ふり返りの担当）
- ログ：`~/Library/Logs/haribow-insta-grow/`。止める：`launchctl bootout gui/$(id -u)/com.haribow.insta-grow`
- Macが寝ていると動かない（WakeSystem で起こす）。木曜までふり返りが来なくても動く

## 素材を作り直す（ローカル・ffmpeg必須）
`uv run --with pillow --with pyyaml --with budoux scripts/build_media.py [--only dict|choreo|cards|carousel] [--sample]`
- 文面：`content/tips.yaml`（コツ）・`content/cta.yaml`（案内）・`content/carousels.yaml`（カルーセル）・`content/plans.yaml`（料金・**LPと揃える**）
- 動画の元：`haribow-yutty-roadmap/videos/dict`（技辞典）・`videos/choreo`（コレオ。末尾5秒の旧タイトル画面は切る）・`online_lesson/コレオライブラリ`（dict.json・criteria）
- デザイン：`scripts/design.py`（紺 #1f294c × アイボリー、差し色 #bd2e1e。Zen Kaku Gothic New）。隠れる範囲＝リール下20%・右端、ストーリー上下250px
- 作り直したら commit → push（Pages で配信される URL を API が取りに行く）

## 鍵
- `IG_TOKEN`（GitHub Secrets）＝ `~/.config/haribow/ig_token` と同じシステムユーザートークン（無期限）。詳細は `~/projects/haribow/SECRETS.md`「Instagram API」
- 手元から手動で触る時は MCP `instagram`（`shared_tools/instagram_mcp/server.py`）

## BGM
`assets/bgm/bgm_a〜c.mp3`（Lyriaで生成・オリジナル）を順番に使う。音割れ防止に alimiter、曲より長い動画は同じ曲を2本クロスフェードでつなぐ。

## まだ無いもの
- 反応の数字（インサイト）：トークンに権限が無い。Metaのログイン設定に instagram_manage_insights を足して再発行が必要
- ストーリーのリンクスタンプ：APIでは付けられない。案内は「プロフィールのリンクから」

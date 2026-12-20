#!/bin/bash
# インスタを伸ばす週の作業（このMacの launchd から毎時起動・週1回だけ本番が走る）
# 2026/12/21 JUNYA「インスタも伸ばしていこう。完全自立で。リマインドなくても。作業も任せる」
#  - 月曜のふり返り（GitHub Actions）が出た後に、Claude Code（無人）が素材を直す・足す → 画像を目で確認 → push
#  - 動画の元・ffmpeg・フォントがこのMacにあるので、Actionsでなくローカルで回す
#  - 報告は GitHub Issue（作ってすぐ閉じる）→ JUNYA にメール
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$HOME/Library/Logs/haribow-insta-grow"; mkdir -p "$LOG_DIR"
WEEK=$(TZ=Asia/Tokyo date '+%G-W%V')
DOW=$(TZ=Asia/Tokyo date '+%u')   # 1=月
TODAY=$(TZ=Asia/Tokyo date '+%Y-%m-%d')
LOCK="$LOG_DIR/done.$WEEK"
LOG="$LOG_DIR/$TODAY.log"
[ -f "$LOCK" ] && exit 0
[ -f "$LOG_DIR/running" ] && [ $(( $(date +%s) - $(stat -f %m "$LOG_DIR/running") )) -lt 7200 ] && exit 0
exec >>"$LOG" 2>&1
echo "=== grow start $(date '+%F %T') week=$WEEK"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

curl -sI -m 10 https://api.anthropic.com >/dev/null || { echo "network down"; exit 0; }
cd "$REPO" || exit 1
git pull -q --rebase || { echo "pull failed"; exit 0; }

# 今週のふり返り（月曜以降の日付の reports/YYYY-MM-DD.md）が来てから動く。水曜を過ぎても来なければ待たずに動く
MON=$(TZ=Asia/Tokyo date -v-$((DOW-1))d '+%Y-%m-%d')
LATEST=$(ls reports/20*.md 2>/dev/null | sed -E 's#.*/##; s#\.md##' | sort | tail -1)
if [[ "${LATEST:-0}" < "$MON" ]] && [ "$DOW" -lt 4 ]; then echo "this week's review not yet ($LATEST < $MON)"; exit 0; fi

touch "$LOG_DIR/running"
OUT=$(claude -p "$(cat scripts/grow_prompt.md)" \
  --model claude-opus-5-5 \
  --permission-mode dontAsk \
  --add-dir "$REPO/../online_lesson" --add-dir "$REPO/../haribow-online-lesson-articles" --add-dir "$REPO/../haribow-yutty-roadmap" \
  --allowedTools "Read" "Edit" "Write" "Glob" "Grep" \
    "Bash(git *)" "Bash(uv run *)" "Bash(python3 *)" "Bash(ffprobe *)" "Bash(ffmpeg *)" "Bash(ls *)" "Bash(mkdir *)" \
  --max-turns 120 --output-format text 2>&1)
RC=$?
rm -f "$LOG_DIR/running"
echo "$OUT"; echo "claude rc=$RC"

if [ $RC -ne 0 ] || [ -z "$OUT" ] || [[ "$OUT" == 失敗：* ]]; then
  echo x >> "$LOG_DIR/fails.$WEEK"
  [ $(wc -l < "$LOG_DIR/fails.$WEEK") -ge 4 ] && touch "$LOCK"   # 週に4回失敗したら、その週はあきらめる（来週また動く）
  [ -f "$LOG_DIR/failmail.$TODAY" ] && exit 0   # 失敗のメールは1日1通まで
  touch "$LOG_DIR/failmail.$TODAY"
  gh issue create -R JunyaUnityDev/haribow-online-insta --title "インスタの週の作業が失敗（$TODAY）" \
    --body "$(printf 'Claude Code が途中で止まりました（rc=%s）。1時間ごとにやり直します。\n\n%s\n\n' "$RC" "${OUT:0:1500}")ログ: ~/Library/Logs/haribow-insta-grow/$TODAY.log" >/dev/null
  exit 0   # ロックを置かない＝次の回に再挑戦
fi
touch "$LOCK"
n=$(gh issue create -R JunyaUnityDev/haribow-online-insta --title "インスタの週の作業 $TODAY" --body "$OUT" | grep -o '[0-9]*$')
[ -n "$n" ] && gh issue close "$n" -R JunyaUnityDev/haribow-online-insta -c "記録用（自動で閉じています）" >/dev/null
echo "=== grow done $(date '+%F %T')"

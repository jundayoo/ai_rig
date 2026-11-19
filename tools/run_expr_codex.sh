#!/bin/zsh
# 表情の絵を Codex(サブスクの image_gen)で 1 枚ずつ作って results/ に回収する。使い方: run_expr_codex.sh 名前...
D=~/dev/tools/ai_rig/source/expr960
for n in "$@"; do
  [ -f $D/results/$n.png ] && { echo "skip $n"; continue; }
  since=$(date +%s)
  codex exec -s read-only --skip-git-repo-check -i $D/base.png < $D/prompt_$n.txt > $D/log_$n.txt 2>&1
  if grep -qiE "api\.openai\.com" $D/log_$n.txt; then echo "PAID-ROUTE? $n"; continue; fi
  tmp=$D/tmp_$n; mkdir -p $tmp
  python3 ~/.claude/skills/codex-image/extract_codex_image.py $tmp --since $since > /dev/null 2>&1
  if [ -f $tmp/codex_img_0.png ]; then mv $tmp/codex_img_0.png $D/results/$n.png; echo "ok $n"; else echo "NOIMG $n"; fi
  rm -rf $tmp
done
echo ALLDONE

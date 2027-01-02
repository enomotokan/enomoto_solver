#!/bin/bash
# 手伝いの台の r60: helper.sh prepA <1|2> (A のビルドと問題の取り寄せ。今すぐ) → helper.sh prepB <1|2> (B3 のビルド。「B3 が決まった」の後) → helper.sh run <1|2> (計測。nohup setsid で)。手順は HELPER.md
set -u
n=$2; H=$(cd "$(dirname "$0")/.." && pwd); R=$(git -C "$H" rev-parse --show-toplevel); V=/home/user/rel040; mkdir -p $V
if [ "$1" = prepA ]; then
  set -e; python3 -c "import highspy" 2>/dev/null || python3 -m pip install -q highspy==1.16.1; git -C "$R" cat-file -e 8aef13d8ba^{commit} 2>/dev/null || { git -C "$R" fetch -q origin ccr-1beed81b-ex0uhq --deepen 5000
    git -C "$R" fetch -q --depth 1 origin 8aef13d8bac155f07daf823f291277b43cd62f0b; }  # A は main の先端で、作業の枝の履歴にはない
  A=$(git -C "$R" rev-parse 8aef13d8ba^{commit}); [ -d $V/A ] || git -C "$R" worktree add -q --detach $V/A "$A"
  (cd $V/A && cargo build --release > ../build_A.log 2>&1 && cp target/release/lib_core.so "python/enomoto_solver/_core.$(python3 -c "import sysconfig; print(sysconfig.get_config_var('SOABI'))").so" && md5sum python/enomoto_solver/_core*.so)
  (cd "$R" && python3 -c "
import sys; sys.path.insert(0, 'scripts'); import run_miplib_benchmark as rb; from pathlib import Path
for p in open('$H/r60_h$n.txt').read().split(): print(p, rb.fetch(p, Path('.miplib_cache')).stat().st_size, flush=True)")
  OPENBLAS_NUM_THREADS=1 python3 "$H/tools/w.py" $V/A "$R/.miplib_cache/$(head -1 "$H/r60_h$n.txt").mps" 20 4 mip; echo 用意 A 済み; exit
fi
if [ "$1" = prepB ]; then
  set -e; bash "$H/tools/mkver.sh" B3; for v in A B3; do OPENBLAS_NUM_THREADS=1 python3 "$H/tools/w.py" $V/$v "$R/.miplib_cache/$(head -1 "$H/r60_h$n.txt").mps" 20 4 mip; done; echo 用意 B 済み; exit
fi
[ "$1" = run ] || { echo "prepA・prepB・run のどれか"; exit 1; }
cd $V; while :; do  # 105 分ごとに切れ目で止めて push し、続ける
  rm -f STOP; (sleep 6300; touch $V/STOP) & T=$!
  REL040_VERS="A B3" REL040_R60=r60_h$n.txt OPENBLAS_NUM_THREADS=1 python3 "$H/tools/run.py" r60 >> run.log 2>&1; rc=$?; kill $T 2>/dev/null
  cp runs.jsonl "$H/runs_h$n.jsonl"; cd "$R"; git add "$H/runs_h$n.jsonl"; git commit -qm "rel040: r60 の手伝い $n の結果 ($(wc -l < $V/runs.jsonl) 走)

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01HrNYnHHEAD5vXdU4MHQrtc"; bash scripts/push_checked.sh ccr-1beed81b-ex0uhq >> $V/push.log 2>&1; cd $V
  [ $rc = 3 ] || break
done
echo "終わり rc=$rc $(date)" >> run.log

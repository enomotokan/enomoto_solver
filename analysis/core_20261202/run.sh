#!/bin/bash
# 2 節の計測: 整数だけの問題 (analysis/cpsat_20261202 の kinds が bin・int、probs.txt) × {def, nocore, coreonly} × 4 ワーカー・種 1・60 秒 → res.jsonl
#   def      : CP-SAT の既定
#   nocore   : ignore_subsolvers:"core" (問題全体の作業者から core を外す。空いた枠は既定の並びの次の作業者が埋める)
#   coreonly : subsolvers:"core" (問題全体の作業者を core だけにする。LNS・FJ・違反の局所探索は既定と同じく回る)
# 1 問の 3 形は続けて回し (同じ機械)、順は問題ごとに回す。途中から再開できる (one.py が済んだ行を飛ばす)。
cd "$(dirname "$0")"
i=0
while read p; do
  case $((i % 3)) in
    0) order="def nocore coreonly";; 1) order="nocore coreonly def";; *) order="coreonly def nocore";;
  esac
  for t in $order; do
    case $t in
      def) python one.py res.jsonl "$p" 4 1 60 def;;
      nocore) python one.py res.jsonl "$p" 4 1 60 nocore 'ignore_subsolvers:"core"';;
      coreonly) python one.py res.jsonl "$p" 4 1 60 coreonly 'subsolvers:"core"';;
    esac
  done
  i=$((i + 1))
done < probs.txt
echo all-done

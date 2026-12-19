#!/bin/bash
# ROWSYMH 段 3 (文字 g) の確かめ (計測の worktree の根から。版を入れた python を PATH の先に置く)。出力は analysis/rowsymh_20261210/fuzz3_*.out。
# 1. 目的だけで対称性を崩した割当の fuzz (scripts/mip_fuzz_symmetric.py、FUZZ_ROWCOST=4、倍率 8、1 問 60 秒まで: 時間切れは突き合わせから外して数える): 再スタートなし (g が木で効く) と既定 (根の再スタートで g を捨てる)、1T・4T
# 2. fuzz_all.sh の組 g (fuzzthreads の一式・支配列 2000 問・symrestart 300 問、1T・4T)
# 3. check_default (既定の道筋が変わらないこと)
# 4. 決定性: misc07 を g で 2 回ずつ (1T・4T)、ノード数と目的値が同じか
cd "$(dirname "$0")/../.."
export OPENBLAS_NUM_THREADS=1
D=analysis/rowsymh_20261210
for t in 1 4; do
  for rs in nr def; do
    O=$D/fuzz3_rowcost_${rs}_t$t.out
    grep -q "^bad " $O 2>/dev/null && continue
    if [ $rs = nr ]; then X="ENOMOTO_MIP_NO_RESTART=1 ENOMOTO_MIP_NO_EARLY_RESTART=1"; else X=""; fi
    ( for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
      env $X FUZZ_TL=${FUZZ_TL:-60} FUZZ_ROWCOST=4 ENOMOTO_MIP_ROWSYMH=g ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_LOG=1 python3 scripts/mip_fuzz_symmetric.py ${N:-150} 100 8 2>$D/logs/fuzz3_rowcost_${rs}_t$t.err | grep -E "^seed|^bad" ) > $O
    grep "ROWSYMH dom" $D/logs/fuzz3_rowcost_${rs}_t$t.err | sed 's/.*usable/usable/' | awk '{c+=$6; n++} END{print "dom lines " n " cuts " c}' >> $O
  done
done
TAGS=g bash $D/fuzz_all.sh
O=$D/check_default_g.out
grep -q "一致" $O 2>/dev/null || python3 analysis/protoscreen_20261124/check_default.py > $O 2>&1
O=$D/det3.out
if ! grep -q "^done" $O 2>/dev/null; then
  : > $O
  for t in 1 4; do
    for r in 1 2; do
      ENOMOTO_MIP_ROWSYMH=g ENOMOTO_MIP_THREADS=$t python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/misc07.mps --time-limit 120 --threads $t 2>/dev/null \
        | python3 -c "import sys,json;[print('t$t r$r', *(json.loads(l).get(k) for k in ('status','objective','nodes'))) for l in sys.stdin if l.startswith('{')]" >> $O
    done
  done
  echo done >> $O
fi
echo FUZZ3DONE

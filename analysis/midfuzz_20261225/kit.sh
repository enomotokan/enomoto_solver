#!/bin/bash
# midfuzz の短い検査一式 (10 分以内)。旧版 a242912a27 で誤った種と、ORBHIDE を切ると誤る種を解き直し、誤りを数える。
# 使い方: bash kit.sh 版の python 置き場 [出力置き場]
#   例: bash kit.sh /home/user/es_fx/python /tmp/kit
# 問題は gen.py で作り直す (bp59 は analysis/packalns_20261225 から)。真値は true_JJTM.jsonl の写しを使う。
set -u
PP=$1; O=${2:-/tmp/claude-0/s/181840682839/scratchpad/kit}
D=$(cd "$(dirname "$0")" && pwd); M=$O/mps
mkdir -p $M; rm -f $O/kit_*.jsonl
for n in 44 84 51; do python3 $D/gen.py $M bp2 $n 1 > /dev/null; done
cp $D/../packalns_20261225/bp59.mps $M/
cp $D/true_JJTM.jsonl $O/true.jsonl
R() { out=$1; env=$2; th=$3; s=$4; shift 4
  MF_LOG=1 MF_ENV="ENOMOTO_MIP_ORBROWS_CHECK=1 $env" OPENBLAS_NUM_THREADS=1 PYTHONPATH=$PP python3 $D/run.py $O/$out $O/true.jsonl $th $s 60 "$@" > /dev/null; }
# A: 既定の設定。旧版 a242912a27 で誤った種 (bp59 s1,s2 / bp2_44 s0 / bp2_84 s0,s1,s3,s4)
R kit_A.jsonl "" 4 0 $M/bp2_44.mps $M/bp2_84.mps
R kit_A.jsonl "" 4 1 $M/bp59.mps $M/bp2_84.mps
R kit_A.jsonl "" 4 2 $M/bp59.mps
R kit_A.jsonl "" 4 3 $M/bp2_84.mps
R kit_A.jsonl "" 4 4 $M/bp2_84.mps
# B: 1 つ目の誤りの直し (ORBHIDE) を外すと誤る種。直しを作り替えるときの確かめ用 (外した版では誤るのが正しい)
# 4T は同じ種でも揺れる (1 回では出ないことがある) ので 3 回
for k in 1 2 3; do
  R kit_B$k.jsonl "ENOMOTO_MIP_ORBHIDE=0" 4 3 $M/bp2_84.mps
  R kit_B$k.jsonl "ENOMOTO_MIP_ORBHIDE=0" 4 4 $M/bp2_84.mps $M/bp59.mps
done
# C: 速さの後退 (dfd5104129 で 13 のまま時間切れ、旧版は根で 12)。HiGHS も 60 秒で解けないので誤りの判定はなし
R kit_C.jsonl "" 4 0 $M/bp2_51.mps
python3 - $O <<'PY'
import json, sys
for g in ('A', 'B1', 'B2', 'B3', 'C'):
    rs = [json.loads(l) for l in open(f'{sys.argv[1]}/kit_{g}.jsonl')]
    for r in rs:
        o = r.get('orbrows', '-').replace('MIP_ORBROWS_CHECK: ', '')
        print(g, r['name'], 's' + r['seed'], r['status'], f"{r['time']:.1f}s", r['objective'], r['bound'], 'true', r['true'], 'ERR' + str(r['bad']) if r['bad'] else 'ok', o[:24])
    print(f'== {g}: 誤り {sum(bool(r["bad"]) for r in rs)}/{len(rs)}')
PY

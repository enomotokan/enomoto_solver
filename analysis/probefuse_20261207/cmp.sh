#!/bin/bash
# 普通のプロービングと LCG のプロービングの手の比べ (段 1): P58 (analysis/cbcimpl_20261029/probs.py、guard 19 問を含む) を 1T・種 1 で、
# 診断 ENOMOTO_MIP_PRBCMP=1 を付けて回し、普通のプロービング 1 回ごとの `PRBCMP {...}` の行を cmp.jsonl に足す (済んだ問題は飛ばす)。
# リポジトリの根から: PYTHONPATH=<ビルド> KPY=<python> bash analysis/probefuse_20261207/cmp.sh   (TL で時間の上限、既定 60 秒)
set -u
cd "$(dirname "$0")/../.."
PY=${KPY:-python3}; R=${RES:-analysis/probefuse_20261207/cmp.jsonl}; touch $R
PROBS=${PROBS:-$(python3 -c "import sys; sys.path.insert(0, 'analysis/cbcimpl_20261029'); from probs import PROBS; print(' '.join(PROBS))")}
for p in $PROBS; do
  if grep -q "\"problem\": \"$p\"," $R; then continue; fi
  ERR=$(mktemp)
  OUT=$(env ENOMOTO_MIP_PRBCMP=1 ENOMOTO_MIP_PRBCMP_MISS=${MISS:-3} ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_LOG=1 timeout $(( ${TL:-60} + 300 )) $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit ${TL:-60} --threads 1 2>$ERR | tail -1)
  python3 - "$p" "$OUT" "$ERR" "$R" <<'PY'
import json, sys
p, out, err, rf = sys.argv[1:]
try:
    r = json.loads(out)
except Exception:
    r = {"status": "crash"}
cmp = []
probing = []
misses = []
miss = None
for l in open(err, errors="replace"):
    if "MIP: PRBCMP miss {" in l:
        # 取りこぼしの数 (段 2): 次の比べの行に付ける
        miss = json.loads(l.split("MIP: PRBCMP miss ", 1)[1])
    elif "MIP: PRBCMP miss " in l:
        misses.append(l.strip()[len("MIP: PRBCMP miss "):][:300])
    elif "MIP: PRBCMP {" in l:
        try:
            c = json.loads(l.split("MIP: PRBCMP ", 1)[1])
        except Exception:
            c = {"bad": l.strip()[:300]}
        if miss is not None:
            c["miss"] = miss
            miss = None
        cmp.append(c)
    elif l.startswith("MIP: probing: ") and "binaries probed" in l:
        probing.append(l.strip()[14:400])
row = {"problem": p, "status": r.get("status"), "time": r.get("time"), "cmp": cmp, "probing": probing, "miss_examples": misses[:200]}
open(rf, "a").write(json.dumps(row, ensure_ascii=False) + "\n")
print(p, r.get("status"), r.get("time"), len(cmp), flush=True)
PY
  rm -f $ERR
done

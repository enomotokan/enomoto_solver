"""数えの走 (logs/<札>_*) の DYNPRE から、G5 の値ごとに [判定, 当たり, 半分, 2 倍, 外す] を問題ごとに出す。python3 cnt_ana.py [札]"""
import ast, collections, glob, gzip, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; tag = sys.argv[1] if len(sys.argv) > 1 else "c_cdef"
KEYS = ["PROBE_PASS_FRAC", "GAP1_ITERMULT", "LIFTSPP_ROWLEN", "FOLD_MAX_RATIO", "SUBMIP_NODES_ROOT", "SUBMIP_NODES_TREE", "OBJP_RR_ROUNDS", "OBJP_RR_GAP", "OBJP_RR_TIME", "RRC_RATE"]
T = collections.defaultdict(dict)
for f in sorted(glob.glob(str(D / f"logs/{tag}_*_s3_ours.log.gz"))):
    p = re.search(tag + "_(.*)_s3_ours", f).group(1)
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("DYNPRE {"):
            for k, v in ast.literal_eval(l[7:]).items():
                if k[2:] in KEYS and v[0]:
                    T[k][p] = [a + b for a, b in zip(T[k].get(p, [0] * 5), v)]
for k in sorted(T, key=lambda k: (KEYS.index(k[2:]), k)):
    t = T[k]; hit = {p: v for p, v in t.items() if v[1]}
    print(f"{k}: {len(t)} 問、当たり {len(hit)} 問: " + ", ".join(f"{p} {v[1]}/{v[0]}" for p, v in sorted(hit.items(), key=lambda e: -e[1][1])[:16]))

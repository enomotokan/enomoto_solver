"""組の形 (t + p + og) の発火の数え。python3 grpcount.py [結果]。t = ROOTLP_CRASH fired、p = POLISH_ROOT p、g = LCGOBJSTEP g の行の数。
発火が 1 つもない問題は既定と同じ道 (o は既定で入っている)。ログは analysis/lcgol_20261224/logs。"""
import gzip, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "lcgol_20261224" / "logs"
K = {"t": "ROOTLP_CRASH fired", "p": "POLISH_ROOT p:", "g": "LCGOBJSTEP g:"}
rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res_grpcnt.jsonl")]
tot = {}
for r in rows:
    th = r["threads"]; f = L / f"{r['tag']}_{r['problem']}_s{r['seed']}{'' if th == 1 else f'_t{th}'}_ours.log.gz"
    s = gzip.open(f, "rt").read(); c = {k: s.count(v) for k, v in K.items()}
    t = tot.setdefault(r["tag"], {"n": 0, "any": 0, "t": 0, "p": 0, "g": 0}); t["n"] += 1; t["any"] += any(c.values())
    for k in K: t[k] += c[k] > 0
    q = r["result"]
    if any(c.values()) or q.get("status") not in ("optimal", "time_limit"):
        print(f"{r['tag']:10s} {r['problem']:24s} 種{r['seed']} t{c['t']} p{c['p']} g{c['g']} {q.get('status')} {q.get('time', 0):.1f}s 解 {q.get('obj', q.get('objective'))} 下界 {q.get('bound')} RSS {r['max_rss_mb']}")
for k, t in tot.items(): print(k, "問題数", t["n"], "どれか", t["any"], "t", t["t"], "p", t["p"], "g", t["g"])

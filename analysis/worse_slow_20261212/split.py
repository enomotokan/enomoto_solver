"""worse_slow: ログから時間の内訳を拾う (前処理・PRELCG・PRECHAIN L・ROOTLCG・LCGBANK・根の LP・木)。
使い方 (リポジトリの根から): python analysis/worse_slow_20261212/split.py [res.jsonl]
秒はどれもログの行が示すもの (`@presolve_mip` は前処理の全体、PRELCG・PRECHAIN L はその内側)。同じ部品が再スタートで何度も出るときは足す。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
res = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else D / "res.jsonl")]
def f(pat, txt, g=1):
    return sum(float(m.group(g)) for m in re.finditer(pat, txt))
def _bank(txt):
    tot, last = 0.0, 0.0
    for m in re.finditer(r"MIP: LCGBANK: q .*?LCG ([0-9.]+)s of", txt):
        v = float(m.group(1))
        if v < last:
            tot += last
        last = v
    return tot + last
rows = []
for r in res:
    p, th, tag = r["problem"], r["threads"], r["tag"]
    lg = D / "logs" / f"{p}_ours_t{th}_{tag}.log.gz"
    txt = gzip.open(lg, "rt").read() if lg.exists() else ""
    pre = [float(x) for x in re.findall(r"@presolve_mip=([0-9.]+)\s*$", txt, re.M)]
    row = {
        "problem": p, "th": th, "tag": tag, "status": r["result"].get("status"), "time": round(r["result"].get("time") or 0, 1),
        "nodes": r["result"].get("nodes"),
        "presolve": round(sum(pre), 1),
        "prelcg": round(f(r"PRELCG summary: secs ([0-9.]+)", txt), 1),
        "prechain": round(f(r"PRECHAIN L: .*?\(([0-9.]+)s\)\s*$", txt), 1),
        "rootlcg_pre": round(f(r"ROOTLCG: before the root LP: closed \w+ \(([0-9.]+)s in this call", txt), 1),
        "rootlcg_l": round(f(r"ROOTLCG l: in the root LP: \d+ LCG runs, ([0-9.]+)s", txt), 1),
        "rootlcg_other": round(f(r"ROOTLCG: (?:after|cut round)[^(]*\(([0-9.]+)s in this call", txt), 1),
        # LCGBANK の行の「LCG x s of y s」は求解ごとの通算なので、求解の切れ目 (通算が減った所) ごとに最後の値を足す
        "bank": round(_bank(txt), 1),
        "bank_runs": len(re.findall(r"MIP: LCGBANK: q ", txt)),
        "restart_checks": len(re.findall(r"MIP: restart check:", txt)),
    }
    rows.append(row)
keys = list(rows[0])
print("\t".join(keys))
for row in rows:
    print("\t".join(str(row[k]) for k in keys))

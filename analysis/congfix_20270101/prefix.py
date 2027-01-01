"""時間切れの問題の道筋の照合: python3 prefix.py 札 → 両腕のログからCONGFIX の行と、指数表記でない小数 (秒など) を除き、整数 (ノード数など) と指数表記の値 (下界・目的値) だけで、先頭から何行一致するかと最初の違い。時計の合う行 (秒だけの違い) は数を全部落とさず、末尾が s の数と括弧の中の秒だけを消す。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; tag = sys.argv[1]; R = [json.loads(l) for l in open(D / f"{tag}.jsonl")]
def log(p, v, a):
    L = gzip.open(D / "logs" / f"{tag}_{p}_{v}_{a}.log.gz", "rt").read().splitlines(); return [re.sub(r"-?\d+\.\d+(e-\d+)?(?![\de])", "#", l) for l in L if "CONGFIX" not in l and not l.startswith("{")]
for r in R:
    if r["arm"] == "c" and r["status"] != "optimal":
        a, b = log(r["problem"], r["var"], "d"), log(r["problem"], r["var"], "c"); k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b))); d = next(x for x in R if x["arm"] == "d" and x["problem"] == r["problem"] and x["var"] == r["var"])
        print(r["problem"], "固定", r["cf"], "根の下界一致", d["root_bound"] == r["root_bound"], f"行 {k}/{len(a)}・{len(b)}\n   d: {a[k][:150] if k < len(a) else ''}\n   c: {b[k][:150] if k < len(b) else ''}")

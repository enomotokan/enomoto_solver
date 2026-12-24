"""run_s6.py の結果をまとめる。
python3 ana_s6.py count res.jsonl [札 (既定 base)]      … 値ごとの [判定, 当たり, 半分, 2 倍, 外す] と、変わる問題の数 (主 m・サブ MIP s)
python3 ana_s6.py diff <基準の札> <腕の札,…|all> res.jsonl…  … 腕ごとに、基準と道筋が違う問題と、違わない問題の数
道筋の比べ: 両方が最適・実行不能で終わっていれば状態・ノード数・目的値・下界。加えて手間の行 (終わりの `TICKS cpu … total`・サブ MIP ごと・ALNS-CP の 1 回ごと、秒を伏せたもの) を、どちらかが時間切れなら
短い方の終わりの 1 行を除いた長さまで比べる (時間切れは止まる所が回ごとに違うので)。"""
import gzip, json, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
def load(fs):
    return [json.loads(l) for f in fs for l in open(f)]
NUM = re.compile(r"\d+(?:\.\d+)?(?:e-?\d+)?\s?(?:ms|us|µs|s|秒)(?![A-Za-z])|(?<=[Ii]n )\d+\.\d+")
def lines(r):
    t = gzip.open(D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", "rt").read()
    return [NUM.sub("#", l) for l in t.splitlines() if "TICKS cpu" in l or "ALNS-CP tid" in l]
if sys.argv[1] == "count":
    tag = sys.argv[3] if len(sys.argv) > 3 else "base"
    S = defaultdict(lambda: [[0] * 5, [0] * 5])
    for r in load([sys.argv[2]]):
        if r["tag"] != tag: continue
        for ln in r["dyn"].values():
            try: d = json.loads(ln)
            except ValueError: continue
            for k, v in d.items():
                if isinstance(v, list) and len(v) == 5:
                    for i, x in enumerate(v):
                        if isinstance(x, (int, float)):
                            S[k][0][i] += x; S[k][1][i] += x > 0
    for k in sorted(S): print(f"{k:28s} 回 {S[k][0]}  問 {S[k][1]}")
else:
    R = load(sys.argv[4:]); base = {(r["problem"], r["seed"]): r for r in R if r["tag"] == sys.argv[2]}
    arms = sys.argv[3].split(",") if sys.argv[3] != "all" else list(dict.fromkeys(r["tag"] for r in R if r["tag"] != sys.argv[2]))
    BL = {}
    for a in arms:
        same, bad = 0, []
        for r in R:
            k = (r["problem"], r["seed"])
            if r["tag"] != a or k not in base: continue
            b = base[k]; x, y = b["result"], r["result"]; fin = [z.get("status") in ("optimal", "infeasible") for z in (x, y)]
            if k not in BL: BL[k] = lines(b)
            p, q = BL[k], lines(r); why = ""
            if all(fin): why = " ".join(f"{f}:{x.get(f)}→{y.get(f)}" for f in ("status", "nodes", "objective", "bound") if x.get(f) != y.get(f))
            n = max(len(p), len(q)) if all(fin) else max(0, min(len(p), len(q)) - 1)
            i = next((i for i in range(n) if i >= min(len(p), len(q)) or p[i] != q[i]), None)
            if i is not None: why += f" 行 {i}/{n}"
            if why: bad.append((k[0], why.strip(), f"{x.get('status')[:4]} {x.get('time')}→{y.get('status')[:4]} {y.get('time')}"))
            else: same += 1
        print(f"## {a}: 同じ {same}、違う {len(bad)}")
        for b in bad: print("   ", *b, sep="  ")

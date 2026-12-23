"""段 2 の表: 書き出したサブ MIP × 解き手。値 (最後の改善の秒) ノード・全体の秒。python3 tab2.py
Hs は HiGHS のログの表の主側の値が最後に変わった時刻、当方は `new incumbent` の最後の時刻 (ログの外側の値だけ)。"""
import gzip, json, re
from pathlib import Path
from tab1 import highs, ours
D = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(D / "res2.jsonl")]


def tlast(it, a):
    t, best = None, None
    for l in gzip.open(D / f"logs2/{it.replace('/', '_')}_{a}.log.gz", "rt"):
        if a[0] == "H":
            m = re.match(r" ([A-Za-z]) .*?%\s+(\S+)\s+(\S+)\s+\S+\s+\d+\s+\d+\s+\d+\s+\S+\s+([\d.]+)s", l)
            if m and m[3] != best: best, t = m[3], float(m[4])
        else:
            m = re.search(r"new incumbent (\S+) at node (\d+) \((\S+)s\)", l)
            if m: t = float(m[3])
    return t


items = list(dict.fromkeys(r["item"] for r in R))
print("項目 | 打ち切り | 段 1 での結果 | Hs | Hb | Os | Osc | Of")
for it in items:
    s, p, k = it.split("/"); s = s.replace("oursc", "ours").replace("highsc", "highs"); x = next(y for y in (highs if s == "highs" else ours)(p) if y["k"] == int(k))
    c = []
    for a in ("Hs", "Hb", "Os", "Osc", "Of"):
        r = next((r for r in R if r["item"] == it and r["arm"] == a), None)
        if not r: c.append("未計測"); continue
        q = r["result"]
        v = q.get("objective"); t = tlast(it, a) if r else None
        c.append(f"{'—' if v is None else format(v, '.8g')} ({'—' if t is None else format(t, '.1f')}) n{q.get('nodes')} {q.get('time') or 0:.1f}s {q.get('status')}")
    print(f"{it} {x['kind']} | {next(q['cutoff'] for q in R if q['item'] == it)} | {x['obj']:.8g} n{x['nodes']} {x['used']:.1f}s | " + " | ".join(c))

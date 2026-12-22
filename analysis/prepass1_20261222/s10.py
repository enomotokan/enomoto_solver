"""試作の確かめの集計: res_p.jsonl の最後の行 (問題, 腕) と logs/<問題>_<腕>.log.gz → 表 (標準出力)。
  python3 s10.py [問題 ...]"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
ARMS = ["base", "def", "leaf", "nbr", "all", "base_px", "prbext", "px_leaf", "px_nbr", "px_all"]
last = {}
for l in open(D / "res_p.jsonl"):
    r = json.loads(l)
    if not r.get("spy") and r["arm"] in ARMS and str(r.get("src", "")).startswith(("43878d30e", "43878d30e+")) or (r["arm"] in ARMS and "+wip" in str(r.get("src", ""))):
        last[(r["problem"], r["arm"])] = r
def stats(p, a):
    f = D / "logs" / f"{p}_{a}.log.gz"
    if not f.exists(): return {}
    e = gzip.open(f, "rt").read()
    # P の呼び出しごとの最後の巡の固定・同値
    units = equiv = 0; last_u = None
    for m in re.finditer(r"PRELCG P engine built|PRELCG P pass \d+: .*?units (\d+), edges \d+, equiv (\d+)", e):
        if m[0].startswith("PRELCG P engine"):
            if last_u: units += last_u[0]; equiv += last_u[1]
            last_u = None
        else: last_u = (int(m[1]), int(m[2]))
    if last_u: units += last_u[0]; equiv += last_u[1]
    en = [tuple(map(int, x)) for x in re.findall(r"ENUM rows (\d+): propagations (\d+), leaves (\d+), leaves failed at the propagation (\d+)", e)]
    rep = re.findall(r"ORBPP_REPROBE: .*?by probing (\d+), free binaries (\d+) -> (\d+).*?\(([0-9.]+)s\)", e)
    pt = re.search(r"^PRETIME total=([0-9.]+).*$", e, re.M)
    st = {k: float(v) for k, v in re.findall(r" ([a-z_0-9]+(?:@re)?)=([0-9.]+)/", pt[0])} if pt else {}
    free = re.search(r"free=(\d+)", pt[0]) if pt else None
    return dict(units=units, equiv=equiv, en_rows=sum(x[0] for x in en), en_prop=sum(x[1] for x in en), en_leaf=sum(x[2] for x in en), en_fail=sum(x[3] for x in en),
                rep_fix=sum(int(x[0]) for x in rep), rep_s=sum(float(x[3]) for x in rep), sym=st.get("sym", 0.0), free=int(free[1]) if free else None,
                enum_rec=st.get("enum_rec@re", 0.0) + st.get("enum_rec", 0.0))
probs = sys.argv[1:] or sorted({p for p, _ in last}, key=lambda p: list(dict.fromkeys(k[0] for k in last)).index(p))
print("| 問題 | 腕 | 秒 | 前処理 | ノード | 目的値 | P の固定 | P の同値 | 前処理の後の自由な列 | 列挙 行/伝播/葉/葉で矛盾 | 列挙の秒 | 対称性の段 | REPROBE 固定 (秒) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for p in probs:
    for a in ARMS:
        r = last.get((p, a))
        if not r: continue
        s = stats(p, a)
        print(f"| {p} | {a} | {r['time']:.1f} | {r['presolve'] or 0:.1f} | {r.get('nodes')} | {r.get('objective')} | {s.get('units')} | {s.get('equiv')} | {s.get('free')} | {s.get('en_rows')}/{s.get('en_prop')}/{s.get('en_leaf')}/{s.get('en_fail')} | {s.get('enum_rec', 0):.1f} | {s.get('sym', 0):.1f} | {s.get('rep_fix')} ({s.get('rep_s', 0):.1f}) |")

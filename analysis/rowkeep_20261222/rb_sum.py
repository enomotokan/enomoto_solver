"""rb (LP の作り直しの広がり) の表: python analysis/rowkeep_20261222/rb_sum.py [行を出す腕の数え上げも]
res_rb_GGo5.jsonl と logs_rb/ (標準エラー) から、問題 × 腕 (off・rk・rkx・offx) ごとに次を出す:
秒・ノード・LP の反復 (TICKSUM lpit)・LU の分解 (builds)・作り直し (NODEPROF lp_rebuild)・ノードの LP の区間 (nl_post) の秒と、
1 ノードあたりの作り直し・1 反復あたりのノードの LP の区間 (ms)。
作り直しの増えた分の秒の見積り = (rk の 1 ノードあたりの作り直し − off の値) × rk のノード × (作り直し 1 回の秒)。
作り直し 1 回の秒は、rk と rkx の同じ問題の「nl_post の秒 / lp_rebuild の回数」の差からは取れないので、ここでは
rk の nl_post の秒のうち反復の比で説明できない分 (rk の 1 反復あたりの区間 − off の値) × rk の反復 を「重くなった分」として出す。"""
import gzip, json, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
ARMS = ["off_t1", "rk_t1", "rkx_t1", "offx_t1"]
R = {}
for l in (D / "res_rb_GGo5.jsonl").read_text().splitlines():
    if l.strip():
        e = json.loads(l); R[(e["problem"], e["cfg"])] = e["result"]


def parse(p, c):
    f = D / "logs_rb" / f"{p}_{c}_s1.log.gz"
    if not f.exists(): return None
    L = gzip.open(f, "rt").read().splitlines()
    t, cnt = {}, {}
    for l in L:
        m = re.match(r"NODEPROF time (\S+)\s+([\d.]+) ms\s+(\d+)", l)
        if m: t[m[1]] = float(m[2]) / 1000
        m = re.match(r"NODEPROF count (\S+)\s+(\d+)\s+(\d+)", l)
        if m: cnt[m[1]] = int(m[2])
    ts = [l for l in L if l.startswith("TICKSUM")]
    tk = dict(re.findall(r"(\w+)=([\d.e+]+)", ts[-1])) if ts else {}
    rs = [l for l in L if l.startswith("ROWSRC:")]
    src = {}
    if rs:
        for m in re.finditer(r" ([+-])(\w+):(\d+):(\d+)/(\d+)", rs[-1].split("|", 1)[1]):
            src[f"{m[1]}{m[2]}:{m[3]}"] = (int(m[4]), int(m[5]))
    return {"t": t, "cnt": cnt, "lpit": int(tk.get("lpit", 0)), "builds": int(tk.get("builds", 0)), "src": src,
            "rowsrc_nodes": int(re.search(r"nodes (\d+)", rs[-1])[1]) if rs else None}


probs = sorted({p for p, _ in R})
print("| 問題 | 腕 | 状態 | 秒 | ノード | 反復 | 反復/ノード | LU 分解 | 作り直し | 作り直し/ノード | ノード LP 区間 秒 | 区間 ms/反復 |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
S = {}
for p in probs:
    for c in ARMS:
        r = R.get((p, c)); g = parse(p, c)
        if r is None or g is None: continue
        n = max(r["nodes"], 1); nl = g["t"].get("nl_post", 0.0); rb = g["cnt"].get("lp_rebuild", 0)
        S[(p, c)] = dict(time=min(r["time"], 120), st=r["status"], n=r["nodes"], it=g["lpit"], lu=g["builds"], rb=rb, nl=nl, src=g["src"])
        print(f"| {p} | {c[:-3]} | {r['status'][:4]} | {r['time']:.1f} | {r['nodes']} | {g['lpit']} | {g['lpit']/n:.1f} | {g['builds']} | {rb} | {rb/n:.2f} | {nl:.1f} | "
              f"{(1000*nl/g['lpit']) if g['lpit'] else 0:.3f} |")
print()
# 1 ノードあたりの作り直しの比 (rk / off) と、1 反復あたりの区間の比
print("| 問題 | 作り直し/ノード off → rk | 区間 ms/反復 off → rk → rkx | 秒 off / rk / rkx / offx |")
print("|---|---|---|---|")
for p in probs:
    if not all((p, c) in S for c in ARMS): continue
    o, k, x, ox = (S[(p, c)] for c in ARMS)
    f = lambda s: s["rb"] / max(s["n"], 1)
    g = lambda s: 1000 * s["nl"] / s["it"] if s["it"] else 0
    print(f"| {p} | {f(o):.2f} → {f(k):.2f} | {g(o):.3f} → {g(k):.3f} → {g(x):.3f} | {o['time']:.1f} / {k['time']:.1f} / {x['time']:.1f} / {ox['time']:.1f} |")
if len(sys.argv) > 1:
    print()
    for p in probs:
        for c in ("off_t1", "rk_t1"):
            if (p, c) in S:
                top = sorted(S[(p, c)]["src"].items(), key=lambda kv: -kv[1][0])[:8]
                print(f"- {p} {c}: " + " ".join(f"{k}={v[0]}/{v[1]}" for k, v in top))

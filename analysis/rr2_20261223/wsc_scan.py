# RR2FIX の WS と =0 の比べ (HEAD5 の依頼 2026-12-24、JCST): python3 wsc_scan.py [res_wsc_JCST.jsonl]
# ログから、走ごとに ROOTRESTART2 の判断の並び・再スタートの回数・根ごとの LP の非零・木に入った時刻と下界・残したカット・ノード数を読み、
# 同じ (問題, 種, スレッド) の WS と =0 の判断の並びが同じかを並べる。
import json, gzip, re, sys, os, math
D = os.path.dirname(os.path.abspath(__file__))
fn = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "res_wsc_JCST.jsonl")
K = {"cut round": "c", "heur resume check": "h", "end": "e"}
def scan(tag, p, s):
    f = os.path.join(D, "logs", f"{tag}_{p}_s{s}_ours.log.gz")
    dec, nnz, kept, tree, w, shr, pco = [], [], [], None, [], [], []
    for l in gzip.open(f, "rt", errors="replace"):
        m = re.match(r"MIP: ROOTRESTART2 (cut round|heur resume check|end)\b.*?next stage ([\d.]+)s x shrink ([\d.]+) vs restart cost ([\d.]+)s.*-> restart (true|false)", l)
        if m:
            dec.append(K[m[1]] + ("T" if m[5] == "true" else "f")); w.append(float(m[2])); shr.append(float(m[3])); continue
        m = re.match(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", l)
        if m: nnz.append(int(m[3])); continue
        m = re.match(r"MIP: restart (\d+) \((\d+) of (\d+) integer columns newly fixed at the root, (\d+) cuts kept\)", l)
        if m: kept.append((int(m[2]), int(m[4]))); continue
        m = re.match(r"MIP: restart (\d+): pseudocost observations: .*observations up (\d+), down (\d+); nodes (\d+)", l)
        if m: pco.append((int(m[2]) + int(m[3]), int(m[4]))); continue
        m = re.match(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+) restarts (\d+) lb (\S+) ub (\S+)", l)
        if m and tree is None: tree = (float(m[1]), int(m[3]), float(m[4]), m[5])
    # 判断の並びは、「restart true の後の同じ根の残りの判定」を含めて全部。根の切れ目は「再スタート」で分ける
    return dict(dec=dec, nnz=nnz, kept=kept, tree=tree, w=w, shr=shr, pco=pco)
R = {}
for l in open(fn):
    r = json.loads(l); arm = r["tag"].split("_")[1]
    R[(r["problem"], r["seed"], r["threads"], arm)] = (r["result"], scan(r["tag"], r["problem"], r["seed"]))
print("| 問題 | T | 種 | 腕 | 秒 | ノード | 再スタート | 判断の並び | 根の LP の非零 | 固めた整数列 / 残したカット | 再スタートの時のノード / 擬似費用の観測 | 木に入った秒 / 下界 | 木の秒 |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
keys = sorted({k[:3] for k in R})
same_tab = {}
for k in keys:
    for arm in ("WS", "0"):
        if k + (arm,) not in R: continue
        x, sc = R[k + (arm,)]
        tr = sc["tree"]
        print(f"| {k[0]} | {k[2]} | {k[1]} | {arm} | {x['time']:.1f}{'' if x['status']=='optimal' else '*'} | {x['nodes']} | {len(sc['kept'])} | {' '.join(sc['dec'])} | {' → '.join(map(str, sc['nnz']))} | {', '.join(f'{a}/{b}' for a, b in sc['kept']) or '—'} | {', '.join(f'{n}/{o}' for o, n in sc['pco']) or '—'} | {f'{tr[0]:.1f} / {tr[2]:.6g}' if tr else '—'} | {f"{x['time'] - tr[0]:.1f}" if tr else '—'} |")
    if k + ("WS",) in R and k + ("0",) in R:
        a, b = R[k + ("WS",)], R[k + ("0",)]
        same_tab[k] = (a[1]["dec"] == b[1]["dec"], math.log((a[0]["time"] + 10) / (b[0]["time"] + 10)), len(a[1]["kept"]), len(b[1]["kept"]))
print("\n判断の並びが同じ組・違う組の (t+10) の比 WS / =0:\n")
print("| 問題 | T | 判断が同じ組 (比) | 判断が違う組 (比) | 違う組の再スタート (WS / =0) |\n|---|---|---|---|---|")
g = lambda v: f"{math.exp(sum(v)/len(v)):.3f}" if v else "—"
for p in sorted({k[0] for k in same_tab}):
    for t in (1, 4):
        ks = [k for k in same_tab if k[0] == p and k[2] == t]
        if not ks: continue
        sm = [same_tab[k][1] for k in ks if same_tab[k][0]]; df = [k for k in ks if not same_tab[k][0]]
        print(f"| {p} | {t} | {len(sm)} ({g(sm)}) | {len(df)} ({g([same_tab[k][1] for k in df])}) | {', '.join(f's{k[1]} {same_tab[k][2]}/{same_tab[k][3]}' for k in df) or '—'} |")

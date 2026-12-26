#!/usr/bin/env python3
"""NODEKIND の行を、ノードの種類ごとに 1 ノードあたりの ms・最初の LP の反復・分解の回数にまとめる: kind.py <ログ>...
(要 ENOMOTO_MIP_XPROF=1 ENOMOTO_MIP_NODEPROF=k。再スタートで何度も出た分は足す)"""
import sys, os, collections
G = [("取り出し・基底を置く", ("m_pop",)), ("伝播ほか LP の前", ("m_prop", "m_pobj", "m_pdual", "m_plit", "m_proof", "p_", "nl_start", "nl_pre", "c_")),
     ("LP へ境界を渡す", ("m_sync",)), ("行の出し入れ", ("lp_",)), ("LU の分解 (始め)", ("w_lu", "setup_lu")), ("被約費用・主の値 (始め)", ("w_d", "s_", "setup1", "wrapper", "between", "outside")),
     ("反復", ("main",)), ("仕上げ", ("bound", "polish", "duals", "finish", "pol_", "after", "impl_drop", "nl_post"))]
def grp(l):
    for g, ps in G:
        if any(l.startswith(p) for p in ps): return g
    return "LP の後 (分枝・被約費用・強分枝・発見的)"
print("| ログ | 種類 | ノード | 最初の LP の数 | 反復/LP | 分解/LP | LP ms/回 | 計 ms/ノード | " + " | ".join(g for g, _ in G) + " | LP の後 |")
print("|---|---|" + "--:|" * (6 + len(G) + 1))
for f in sys.argv[1:]:
    lp = collections.defaultdict(lambda: collections.Counter()); tm = collections.defaultdict(collections.Counter); raw = collections.defaultdict(collections.Counter)
    for s in open(f, errors="replace"):
        if s.startswith("NODEKIND lp"):
            w = s.split()
            for x in w[3:]:
                k, v = x.split("="); lp[w[2]][k] += int(v)
        elif s.startswith("NODEKIND time"):
            w = s.split(); tm[w[2]][grp(w[3])] += float(w[4]); raw[w[2]][w[3]] += float(w[4])
    b = os.path.basename(f)[:-4]
    for k in ("child", "sibling", "queue"):
        a = lp[k]; n = max(a["nodes"], 1); q = max(a["lps"], 1); t = tm[k]
        print(f"| {b} | {k} | {a['nodes']} | {a['lps']} | {a['iters']/q:.1f} | {a['builds']/q:.2f} | {a['ns']/q/1e6:.3f} | {sum(t.values())/n:.3f} | " + " | ".join(f"{t[g]/n:.3f}" for g, _ in G) + f" | {t['LP の後 (分枝・被約費用・強分枝・発見的)']/n:.3f} |")
    if "-v" in os.environ.get("KV", ""):
        for k in ("child", "queue"): print(k, [(l, round(v / max(lp[k]["nodes"], 1), 4)) for l, v in raw[k].most_common(22)])

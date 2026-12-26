#!/usr/bin/env python3
"""NODEKIND の行から、木の時間 (根・サブ MIP を除く) の内訳と、待ち行列のノードの手間を減らしたときの机上の比べ: kind2.py <札...のログ dir> <問題>...
待ち行列のノード 1 個あたり ms: 取り出し・基底 / LU / 解の始め / 反復 / 仕上げ / その他 / 分離とその後。"""
import sys, collections
d = sys.argv[1]
def load(f):
    lp = collections.defaultdict(collections.Counter); tm = collections.defaultdict(collections.Counter)
    for s in open(f, errors="replace"):
        w = s.split()
        if s.startswith("NODEKIND lp"):
            for x in w[3:]:
                k, v = x.split("="); lp[w[2]][k] += int(v)
        elif s.startswith("NODEKIND time"): tm[w[2]][w[3]] += float(w[4])
    return lp, tm
C = {"pop": ("m_pop",), "lu": ("w_lu", "setup_lu"), "start": ("w_d", "s_", "setup1", "wrapper", "between", "outside", "impl_drop"), "iter": ("main",), "fin": ("bound", "polish", "duals", "finish", "pol_", "after", "nl_post")}
def split(t):
    o = collections.Counter()
    for l, v in t.items():
        o[next((g for g, ps in C.items() if any(l.startswith(p) for p in ps)), "oth")] += v
    return o
print("| 問題 | 腕 | 子 (兄弟を含む) 個 | ms/個 | 待ち 個 | ms/個 | 取り出し | LU | 始め | 反復 | 仕上げ | ほか | 分離とその後 | 分離した割合 | 木の秒 | 待ちの割合 | うち LU+始め+取り出し | うち反復 | うち分離後 |")
print("|---|---|" + "--:|" * 17)
R = {}
for p in sys.argv[2:]:
    for a in ("d", "p10"):
        lp, tm = load(f"{d}/{a}_{p}.log")
        nc = lp["child"]["nodes"] + lp["sibling"]["nodes"]; tc = sum(tm["child"].values()) + sum(tm["sibling"].values())
        nq = max(lp["queue"]["nodes"], 1); q = split(tm["queue"]); sep = sum(tm["queue_sep"].values()); tq = sum(q.values()) + sep; tot = tc + tq
        pre = q["pop"] + q["lu"] + q["start"]
        print(f"| {p} | {a} | {nc} | {tc/nc:.2f} | {nq} | {tq/nq:.2f} | " + " | ".join(f"{q[k]/nq:.2f}" for k in ("pop", "lu", "start", "iter", "fin", "oth")) + f" | {sep/nq:.2f} | {100*lp['queue_sep']['nodes']/nq:.0f}% | {tot/1e3:.0f} | {100*tq/tot:.0f}% | {100*pre/tot:.1f}% | {100*q['iter']/tot:.0f}% | {100*sep/tot:.0f}% |")
        R[p, a] = dict(n=nc + nq, tot=tot, pre=pre, it=q["iter"], sep=sep, nq=nq, tcn=tc / nc)
print("\n1 ノードあたり ms の比 潜り 10 / 既定 (道筋はそのまま、両方の腕の待ち行列のノードから引く)")
print("| 問題 | いま | LU・始め・取り出しが 0 | 最初の LP の反復が半分 | 分離とその後が 0 | 3 つとも |")
print("|---|--:|--:|--:|--:|--:|")
for p in sys.argv[2:]:
    a, b = R[p, "d"], R[p, "p10"]
    def r(f): return (b["tot"] - f(b)) / b["n"] / ((a["tot"] - f(a)) / a["n"])
    print(f"| {p} | {r(lambda x:0):.2f} | {r(lambda x:x['pre']):.2f} | {r(lambda x:x['it']/2):.2f} | {r(lambda x:x['sep']):.2f} | {r(lambda x:x['pre']+x['it']/2+x['sep']):.2f} |")

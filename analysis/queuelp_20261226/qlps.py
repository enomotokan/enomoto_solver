#!/usr/bin/env python3
"""`ENOMOTO_MIP_QLPSHADOW` の QLPS の行を集計する: qlps.py <ログ dir> <問題>...
k0 今のまま / p0 保存した LP / p1 + 分枝 / p2 保存した行 + 今の境界 / q1 今の行 + 保存した境界 + 分枝 / nb 保存した置き場所も渡す /
id 子を保存した行で解き切った基底 (ir: 消えたカットも戻す) / sb 強分枝の子の基底 (sr: 同) / pv 直前に解いた LP の基底 /
lv 後から加わったカットを外して解き、破れたものだけ足して解き直す (l1.. の合計)"""
import re, sys
d = sys.argv[1]
def load(f):
    R = []
    for s in open(f, errors="replace"):
        if not s.startswith("QLPS "): continue
        w = s.split(); r = {"lvadd": 0, "lvr": 0}; i = 1
        while i + 1 < len(w):
            k, v = w[i], w[i + 1]; i += 2
            if "/" in v:
                a = v.split("/"); it, us = int(a[0]), int(a[1])
                m = re.match(r"l(\d+):(\d+)$", k)
                if m:
                    r["lv"] = (r["lv"][0] + it, r["lv"][1] + us, a[2]); r["lvadd"] += int(m[2]); r["lvr"] += 1
                else: r[k] = (it, us, a[2])
            elif k != "over": r[k] = int(v)
        R.append(r)
    return R
D = {p: load(f"{d}/qs_{p}.log") for p in sys.argv[2:]}
n1 = lambda R, k, j=0: sum(r[k][j] for r in R) / max(len(R), 1)
print("反復の内訳 (1 個あたりの平均の反復)\n| 問題 | 個 | 本物 | k0 | 保存した LP のまま p0 | + 分枝 p1 | 保存した行 + 今の境界 p2 | 今の行 + 保存した境界 q1 | 加わったカット | 消えたカット (効いていた) | 境界の変わった列 | 保存から取り出しまでのノード |\n|---|" + "--:|" * 11)
for p, R in D.items():
    R = [r for r in R if "k0" in r]
    if not R: print(p, "なし"); continue
    m = lambda k: sum(r[k] for r in R) / len(R)
    print(f"| {p} | {len(R)} | " + " | ".join(f"{n1(R,k):.0f}" for k in ("act", "k0", "p0", "p1", "p2", "q1")) + f" | {m('added'):.0f} | {m('miss'):.1f} | {m('bounds'):.0f} | {m('age'):.0f} |")
print("\n出発の基底の候補 (同じノードの組で、反復の合計の比・時間の合計の比、今のまま = 1)\n| 問題 | " + " | ".join(("nb 置き場所", "id 解き切り", "ir + 消えた行", "sb 強分枝", "sr + 消えた行", "pv 直前の LP", "lv 破れた分だけ", "p2 後のカットなし")) + " | 強分枝した割合 | 最適で使える割合 | lv で足した割合 |\n|---|" + "--:|" * 11)
for p, R in D.items():
    R = [r for r in R if "k0" in r]
    if not R: continue
    c = []
    for k in ("nb", "id", "ir", "sb", "sr", "pv", "lv", "p2"):
        Q = [r for r in R if k in r]
        c.append("–" if not Q else f"{sum(r[k][0] for r in Q)/max(sum(r['k0'][0] for r in Q),1):.2f}・{sum(r[k][1] for r in Q)/sum(r['k0'][1] for r in Q):.2f}" + (f" ({len(Q)})" if len(Q) < len(R) else ""))
    t = sum(r["sbtried"] for r in R); u = sum("sb" in r for r in R)
    print(f"| {p} | " + " | ".join(c) + f" | {100*t/len(R):.0f}% | {100*u/len(R):.0f}% | {100*sum(r['lvadd'] for r in R)/max(sum(r['added'] for r in R),1):.0f}% |")
# 木の時間のうち消える割合 (%): 取り出したノードの最初の LP の割合 (kind2 と同じ計時、d_<問題>.log) × (1 − 時間の比)。負は遅くなる
if len(sys.argv) > 2:
    import os, importlib.util, io, contextlib
    kd = os.environ.get("KIND_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs"))
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kind2.py")).read().split('print("| 問題')[0]
    g = {}; a0 = sys.argv; sys.argv = ["x", kd]; exec(src, g); sys.argv = a0
    print("\n木の時間のうち消える割合 (%)\n| 問題 | 最初の LP の割合 | nb | ir (子を解く手間は数えない) | ir − 子を解く手間 (全部取り出されたとして) | 強分枝の子の基底 (使えるノードだけ) | pv | lv | 後のカットが全部なし (届かない上限) |\n|---|" + "--:|" * 8)
    for p, R in D.items():
        R = [r for r in R if "k0" in r and "act" in r]
        if not R: continue
        lp, tm = g["load"](f"{kd}/d_{p}.log"); q = g["split"](tm["queue"])
        tot = sum(sum(tm[k].values()) for k in ("child", "sibling", "queue", "queue_sep"))
        sh = 100 * sum(q[k] for k in ("lu", "start", "iter", "fin")) / tot
        T = lambda k, Q=R: sum(r[k][1] for r in Q)
        A = T("k0"); sv = lambda k: sh * sum(r["k0"][1] - r[k][1] for r in R if k in r) / A
        print(f"| {p} | {sh:.1f} | {sv('nb'):.1f} | {sv('ir'):.1f} | {sv('ir') - sh * T('p1') / A:.1f} | {sv('sr'):.1f} | {sv('pv'):.1f} | {sv('lv'):.1f} | {sv('p2'):.1f} |")

"""強分枝の対称な候補の数えの集計。python3 ana.py > ana.md。秒の割合の分母は求解の秒 (診断の秒を引いたもの)"""
import json, glob
S = json.load(open("sets.json")); R = {r["problem"]: r for f in sorted(glob.glob("res_?.jsonl")) for r in map(json.loads, open(f))}
B = ("root", "tree", "sub")
for name in ("p58", "sym"):
    P = [p for p in S[name] if p in R]; bad = [p for p in P if not R[p]["dyncount"]]; P = [p for p in P if R[p]["dyncount"]]
    print(f"\n## {name}: {len(P)} 問 (数えの行がない {bad})\n")
    s = lambda p, k, bs=B: sum(R[p]["dyncount"][b][k] for b in bs)
    T = {p: max(R[p]["result"].get("time", 120) - s(p, "diag_ns") / 1e9, .01) for p in P}
    share = lambda p, k: s(p, k) / 1e9 / T[p]
    print("| 区分 | 候補 | 重なり | (c) の軌道だけ | 重なりの秒/強分枝の秒 | 反復 | 手間 | 強分枝の秒 | 共有で省ける候補 (重なり以外) |\n|---|---|---|---|---|---|---|---|---|")
    for b in B:
        a = {k: sum(R[p]["dyncount"][b][k] for p in P) for k in R[P[0]]["dyncount"][b]}; q = lambda x, y: f"{100*a[x]/max(a[y],1):.2f}%"
        print(f"| {b} | {a['cand']} | {a['dup']} ({q('dup','cand')}) | {a['of_dup']} | {q('dup_ns','ns')} | {q('dup_iters','iters')} | {q('dup_ticks','ticks')} | {a['ns']/1e9:.1f} | {a['sh']} ({a['sh_new']}) |")
    a = {k: sum(s(p, k) for p in P) for k in R[P[0]]["dyncount"]["root"]}
    print("\n値の比べ (片側ずつ):", {k: a[k] for k in ("eq9", "eq6", "eq4", "ne", "both_cut", "one_cut", "capped")})
    print("\n広げられる固定:", {k: a[k] for k in ("nodes", "nodes_sym", "cut1", "cut1_orb", "ext_fix", "ext_later", "ext_node")})
    tt = sum(T.values()); print("\n全体の秒に対する割合: " + "、".join(f"{n} 合計で {100*a[k]/1e9/tt:.2f}%・問題の平均 {100*sum(share(p,k) for p in P)/len(P):.2f}%" for n, k in (("強分枝", "ns"), ("重なり", "dup_ns"), ("共有", "sh_ns"), ("共有 (重なり以外)", "sh_new_ns"), ("どちらか", "any_ns"))))
    print("\n重なりが 1% 以上の問題:", sum(share(p, "dup_ns") >= .01 for p in P), " どちらかが 1% 以上:", sum(share(p, "any_ns") >= .01 for p in P), "\n")
    print("| 問題 | 状態 | 秒 | ノード | 強分枝 % | 候補 | 重なり | 重なり % | 共有 (重なり以外) % | どちらか % | 片側刈り/うち軌道あり | 広げる固定 (後で自分でも) | 群の由来 |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for p in sorted(P, key=lambda p: -share(p, "any_ns")):
        if s(p, "dup") + s(p, "sh") + s(p, "ext_fix") == 0: continue
        r = R[p]["result"]; print(f"| {p} | {r['status']} | {T[p]:.1f} | {r.get('nodes')} | {100*share(p,'ns'):.1f} | {s(p,'cand')} | {s(p,'dup')} | {100*share(p,'dup_ns'):.2f} | {100*share(p,'sh_new_ns'):.2f} | {100*share(p,'any_ns'):.2f} | {s(p,'cut1')}/{s(p,'cut1_orb')} | {s(p,'ext_fix')} ({s(p,'ext_later')}) | {R[p]['dyncount']['src']} |")

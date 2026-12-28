"""腕 prof の NODEPROF・NODEKIND を、ノードの処理の段ごとの秒・割合・1 ノードあたりの µs・回数にまとめる: python3 parts.py <結果.jsonl> <秒>
段の時間は外側の求解の印の間 (NODEPROF)。サブ MIP は「解探し (大近傍)」に全部入る。根 (最初の印まで) と再スタートの前は入らない。
ノードの LP は、NODEKIND の LP の中の印の比 (サブ MIP を除く。強分枝の子の LP も混じる) で「始まり・反復・終わり」に分ける。"""
import collections, json, re, sys
O, TL = sys.argv[1], float(sys.argv[2])
G = {"m_pop": "待ち行列・定義域の切替・基底の復元", "r_pre": "待ち行列・定義域の切替・基底の復元", "r_basis": "待ち行列・定義域の切替・基底の復元", "r_d": "待ち行列・定義域の切替・基底の復元", "m_plunge": "待ち行列・定義域の切替・基底の復元",
     "m_child": "子を作る", "m_endlp": "子を作る", "m_prop": "伝播 (行・目的)", "m_pobj": "伝播 (行・目的)", "m_sync": "伝播 (行・目的)",
     **{k: "双対証明 (伝播と学び)" for k in ("p_enter", "p_refresh", "p_delta", "p_scan", "p_rowprop", "p_other", "p_conflict", "m_pdual")}, "m_plit": "衝突の節", "m_proof": "カットの溜めの伝播",
     "nl_start": "ノードの LP", "nl_pre": "ノードの LP", "nl_post": "ノードの LP", "m_lpstat": "LP の後の処理", "m_frac": "LP の後の処理", "r_fix": "被約費用の固定", "r_prop": "被約費用の固定", "r_sync": "被約費用の固定", "m_redcost": "被約費用の固定",
     "m_round": "解探し (毎ノードの丸め)", "m_heur": "解探し (大近傍・LCG)", "m_dive": "解探し (潜り)", "m_presep": "分離", "m_pool": "分離", "m_sb": "分枝の選択 (強分枝)"}
ST = {"between", "outside", "impl_drop", "s_cost", "s_delta", "s_cache", "s_crash", "w_lu", "w_d", "s_warm", "setup1", "setup_lu", "s_alloc", "s_price", "s_pre_xb", "s_xb", "s_fresh_d", "s_rest"}
EN = {"finish", "polish", "duals", "bound", "pol_cost", "pol_d", "pol_xb", "wrapper", "after"}; IT = {"main", "main_ext", "main_inf", "main_lim"}
T = {}; Q = {}
for d in map(json.loads, open(O)):
    if d["arm"] != "prof" or d["tl"] != TL: continue
    t, n, c = collections.Counter(), collections.Counter(), {}; k = collections.Counter()
    for l in open(f"{O}.log/{d['p']}.prof.s{d['seed']}.t{TL:g}.txt"):
        if m := re.match(r"NODEPROF time (\S+)\s+([\d.]+) ms\s+(\d+)", l): t[G.get(m[1], m[1])] += float(m[2]); n[m[1]] += int(m[3])
        if m := re.match(r"NODEPROF count (\S+)\s+(\d+)\s+(\d+)", l): c[m[1]] = (int(m[2]), int(m[3]))
        if (m := re.match(r"NODEKIND time (\S+) (\S+) ([\d.]+)", l)) and m[1] != "sub": k["始まり" if m[2] in ST else "終わり" if m[2] in EN else "反復" if m[2] in IT else "他"] += float(m[3])
    key = d["p"] + ("" if d["seed"] == "1" else " s" + d["seed"]); T[key] = (t, d); s = sum(k[x] for x in ("始まり", "反復", "終わり")) or 1
    Q[key] = (n, c, {x: k[x] / s for x in ("始まり", "反復", "終わり")})
K = sorted({g for t, _ in T.values() for g in t}, key=lambda g: -sum(t[g] / max(sum(t.values()), 1e-9) for t, _ in T.values()))
print("| 段 | " + " | ".join(T) + " |\n|---|" + "---:|" * len(T))
print("| 秒 / 木の印の和 (秒) | " + " | ".join(f"{d['time']:.1f} / {sum(t.values())/1e3:.1f}" for t, d in T.values()) + " |")
print("| ノード | " + " | ".join(str(d["nodes"]) for _, d in T.values()) + " |")
for g in K: print(f"| {g} | " + " | ".join(f"{100*t[g]/max(sum(t.values()),1e-9):.1f}% ({1e3*t[g]/max(d['nodes'],1):.1f})" for t, d in T.values()) + " |")
print("| LP の中: 始まり / 反復 / 終わり | " + " | ".join(" / ".join(f"{100*q[x]:.0f}" for x in ("始まり", "反復", "終わり")) for _, _, q in Q.values()) + " |")
for l, h in (("nl_post", "ノードの LP の回数 / ノード"), ("m_sb", "分枝の選択の回数 / ノード"), ("m_presep", "分離のラウンド / ノード"), ("p_scan", "双対証明の走査 / ノード")):
    print(f"| {h} | " + " | ".join(f"{Q[p][0][l]/max(T[p][1]['nodes'],1):.3f}" for p in T) + " |")

"""NODEPROF の集計: python summ2.py [問題 ...] → 標準出力 (tree.md の表)。prof/<問題>.np.log を読む。
区間は印から印まで (その間の LP・サブ MIP を含む)。最初の印 (根の後) までは数えない。"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
# 区間をまとめる: 名前 → 段
GROUP = {"m_pop": "選択・定義域の切替・基底の復元", "r_pre": "選択・定義域の切替・基底の復元", "r_basis": "選択・定義域の切替・基底の復元", "r_d": "選択・定義域の切替・基底の復元",
         "m_prop": "伝播 (行)", "m_pobj": "伝播 (目的)", "p_enter": "双対証明", "p_refresh": "双対証明", "p_delta": "双対証明", "p_scan": "双対証明", "p_rowprop": "双対証明",
         "p_other": "双対証明", "p_conflict": "双対証明", "m_pdual": "双対証明", "m_plit": "衝突の節", "m_proof": "カットプールの伝播", "m_sync": "その他の伝播 (orbitope など)",
         "nl_start": "LP の前", "nl_pre": "LP の前", "nl_post": "ノードの LP", "m_lpstat": "LP の後 (年齢・擬似費用)", "m_frac": "LP の後 (年齢・擬似費用)",
         "r_fix": "被約費用の固定", "r_prop": "被約費用の固定", "r_sync": "被約費用の固定", "m_redcost": "被約費用の固定",
         "m_round": "丸め (毎ノード)", "m_heur": "大近傍探索 (サブ MIP)", "m_dive": "潜り", "m_pool": "ノードの分離", "m_sb": "分枝の選択 (強分枝を含む)",
         "m_endlp": "分枝の後", "m_child": "子の作成・待ち行列", "tail": "終わり"}
names = sys.argv[1:] or sorted(p.name[:-7] for p in (D / "prof").glob("*.np.log"))
allg = {}
for n in names:
    txt = (D / "prof" / f"{n}.np.log").read_text()
    res = next((json.loads(l[7:]) for l in txt.splitlines() if l.startswith("RESULT ")), {})
    tm, cnt = {}, {}
    for l in txt.splitlines():
        m = re.match(r"NODEPROF time (\S+)\s+([\d.]+) ms\s+(\d+)", l)
        if m: tm[m.group(1)] = tm.get(m.group(1), 0) + float(m.group(2))
        m = re.match(r"NODEPROF count (\S+)\s+(\d+)\s+(\d+)", l)
        if m:
            a = cnt.setdefault(m.group(1), [0, 0]); a[0] += int(m.group(2)); a[1] += int(m.group(3))
    tot = sum(tm.values()); no = res.get("nodes") or 0
    g = {}
    for k, v in tm.items(): g[GROUP.get(k, k)] = g.get(GROUP.get(k, k), 0) + v
    allg[n] = (g, tot)
    print(f"\n### {n} (木の区間の和 {tot/1e3:.1f} 秒、ノード {no}、{res.get('status')}、反復 {res.get('lp_iterations')})\n")
    print("| 段 | 秒 | 割合 | µs/ノード |\n|---|---:|---:|---:|")
    for k, v in sorted(g.items(), key=lambda x: -x[1]):
        if v / tot >= 0.005: print(f"| {k} | {v/1e3:.2f} | {100*v/tot:.1f}% | {1e3*v/max(no,1):.1f} |")
    print("\n回数 (呼び・量の和): " + "; ".join(f"{k} {a[0]}・{a[1]}" for k, a in sorted(cnt.items())))
    if "pf_scan" in cnt:
        s, z, pl = cnt["pf_scan"], cnt["pf_zero"], cnt["pf_pool"]
        print(f"\n双対証明: 1 回あたり 証明 {pl[1]/max(pl[0],1):.0f}、調べた {s[1]/max(s[0],1):.0f}、そのうち差分 0 {z[1]/max(z[0],1):.0f} ({100*z[1]/max(s[1],1):.0f}%)")
    if "dom_undo" in cnt:
        u, un = cnt["dom_undo"], cnt["dom_undo_nnz"]
        print(f"定義域の戻し: 1 回あたり 変更 {u[1]/max(u[0],1):.0f}、列の非零 {un[1]/max(un[0],1):.0f} (ノードあたり {un[1]/max(no,1):.0f})")
    if "cl_chk" in cnt:
        c, ll = cnt["cl_chk"], cnt["cl_live_lits"]
        print(f"衝突の節: 1 回あたり 調べた節 {c[1]/max(c[0],1):.0f}、残っているリテラル {ll[1]/max(ll[0],1):.0f}")
    if "lp_rebuild" in cnt:
        r = cnt["lp_rebuild"]
        print(f"LP の標準形の作り直し: {r[0]} 回 (ノードあたり {r[0]/max(no,1):.3f})、1 回の非零 {r[1]/max(r[0],1):.0f}")
print("\n### 段の割合 (問題ごと)\n")
keys = sorted({k for g, _ in allg.values() for k in g}, key=lambda k: -sum(g.get(k, 0) / t for g, t in allg.values()))
print("| 段 | " + " | ".join(allg) + " |\n|---|" + "---:|" * len(allg))
for k in keys:
    if max(g.get(k, 0) / t for g, t in allg.values()) >= 0.01:
        print(f"| {k} | " + " | ".join(f"{100*g.get(k,0)/t:.1f}%" for g, t in allg.values()) + " |")

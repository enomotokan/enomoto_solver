"""計装の版 (腕 nc・nc4) のログを段ごとの秒・割合・1 節の µs・「結果なし」の秒にまとめる。
python3 parts.py <結果.jsonl> [nc|nc4] [詳しく (区間ごと) なら d]
区間の表 NCTIME: 札 [結果あり, 結果なし, 区別なし] の ns。スレッドの分は足し合わせる (4T の秒はスレッド秒)。"""
import collections as C, json, sys
O = sys.argv[1] if len(sys.argv) > 1 else ""; ARM = sys.argv[2] if len(sys.argv) > 2 else "nc"; DET = "d" in sys.argv[3:]
G = {}
def g(name, *ks):
    for k in ks: G[k] = name
g("節の LP", "nl_start", "nl_pre", "nl_post"); g("カットの後の解き直しの LP", "nc_start", "nc_pre", "nc_post"); g("ほかの解き直しの LP", "nr_start", "nr_pre", "nr_post")
g("伝播: 元の行・目的", "m_prop", "m_pobj"); g("伝播: 双対証明", "p_enter", "p_refresh", "p_delta", "p_scan", "p_absorb", "p_rowprop", "p_other", "m_pdual"); g("伝播: 衝突の節", "m_plit"); g("伝播: カットの溜め", "m_proof"); g("伝播: 対称性", "m_orb")
g("衝突解析と学び", "a_conf", "a_proof", "p_conflict"); g("被約費用の固定", "r_pre", "r_basis", "r_d", "r_scan", "r_fix", "r_prop", "r_sync", "m_redcost")
g("分離", "m_presep", "m_sepcut", "m_pool"); g("強分枝", "m_sb"); g("分枝の点数だけ", "m_sel")
g("解探し: 毎節の丸め", "m_round"); g("解探し: 大近傍", "h_lns"); g("解探し: 時分け・局所", "h_hyb"); g("解探し: 潜り", "m_dive"); g("LCG", "h_lcg", "w_lcgrole"); g("解探し: 4T の役 (大近傍・改善)", "h_swing", "h_role", "h_polish")
g("待ち行列と復元", "m_plunge", "m_pop", "q_pop", "q_take", "q_dom", "q_setb", "q_clean", "q_premap", "q_origmap", "s_dom"); g("子を作る", "m_child"); g("LP の後の処理", "m_lpstat", "m_frac", "m_endlp"); g("節の前の雑務", "m_pre", "m_sync", "m_top", "m_cont")
g("4T: 待ち", "w_idle"); g("4T: 錠・分け合い", "w_lock", "w_sync"); g("根・再スタート", "root"); g("終わり", "m_tail")
ST = {"between", "outside", "impl_drop", "s_cost", "s_delta", "s_cache", "s_crash", "w_lu", "w_d", "s_warm", "setup1", "setup_lu", "s_alloc", "s_price", "s_pre_xb", "s_xb", "s_fresh_d", "s_rest"}
IT = {"main", "main_ext", "main_inf", "main_lim"}
def load(f):
    t, th, c, lp = C.defaultdict(lambda: [0]*6), [], C.Counter(), C.Counter()
    for l in open(f):
        w = l.split()
        if not w: continue
        if w[0] == "NCTHREAD": th.append((float(w[3]), float(w[5])))
        elif w[0] == "NCTIME":
            for i in range(6): t[w[2]][i] += int(w[3+i])
        elif w[0] == "NCCOUNT": c[w[2]] += int(w[4]); c["n:"+w[2]] += int(w[3])
        elif w[0] == "NCLP": lp[int(w[2]), w[3]] += int(w[4])
    return t, th, c, lp
def main():
    for d in map(json.loads, open(O)):
        if d["arm"] != ARM: continue
        t, th, c, lp = load(f"{O}.log/{d['p']}.{d['arm']}.s{d['seed']}.txt")
        n = c["nodes"] or d["nodes"] or 1
        S = C.defaultdict(lambda: [0.0]*3)
        for k, v in t.items():
            e = S[k if DET else G.get(k, "?" + k)]
            for i in range(3): e[i] += v[i]/1e9
        tot = sum(sum(v) for v in S.values()); wall = sum(x for x, _ in th); cpu = sum(x for _, x in th)
        root = sum(sum(S[k]) for k in ("根・再スタート", "終わり", "root", "m_tail") if k in S); tree = tot - root
        print(f"\n## {d['p']} 種 {d['seed']} {ARM}: {d['status']} {d['time']:.1f} 秒、節 {n}、区間の和 {tot:.1f} / 壁 {wall:.1f} = {100*tot/max(wall,1e-9):.1f}%、CPU/壁 {cpu/max(wall,1e-9):.3f}、木 {tree:.1f} スレッド秒、{1e6*tree/n:.0f} µs/節")
        for k, v in sorted(S.items(), key=lambda e: -sum(e[1])):
            s = sum(v)
            if s < 0.003*tree: continue
            print(f"  {k:<28s} {s:8.2f} s {100*s/tree:5.1f}% {1e6*s/n:8.1f} µs/節  あり {100*v[0]/tree:5.1f}% なし {100*v[1]/tree:5.1f}%")
        for k, nm in ((0, "節の LP"), (2, "カットの後"), (4, "ほか"), (6, "強分枝など"), (8, "サブ MIP")):
            a = C.Counter()
            for (q, l), ns in lp.items():
                if k >= 6 and (l == "between" or l not in ST | IT): continue
                if q in (k, k+1) and (k < 8 or q == 8): a[("始まり" if l in ST else "反復" if l in IT else "終わり"), q - k] += ns/1e9
            s = sum(a.values())
            if s > 0.003*tree: print(f"  LP の中 {nm}: {s:.2f} s: " + " ".join(f"{x}{'(同じ基底)' if y else ''} {v:.2f}" for (x, y), v in sorted(a.items())))
        print("  数: " + " ".join(f"{k}={v}" for k, v in sorted(c.items()) if not k.startswith("n:")))
if __name__ == "__main__": main()

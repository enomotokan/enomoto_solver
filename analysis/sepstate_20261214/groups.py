"""count.py の結果 (fields.json) から、separation.rs が触る Solver のフィールドを群に分けた表 (fields_sep.md) を作る:
python analysis/sepstate_20261214/count.py /tmp/fields.json && python analysis/sepstate_20261214/groups.py /tmp/fields.json"""
import json, sys
from pathlib import Path
G = {
    "A LP のカット行の付帯 (LP の行と並ぶ)": "cut_age cut_ids next_cut_id cut_norm merged_cuts ts_cut_ids local_cut_ids dom_cut_ids d2b_readd_ids dcut_weak root_seen_ids root_dual_ids row_log ts2_id0 d2b_rows extra_sep_rows",
    "B カットプール": "cut_pool pool_arena pool_age pool_hash cut_pool_keys cut_pool_nnz pool_prop pool_u pool_idx pool_val pool_start pool_nocap lift_pool gct_lo gct_up cpp learned2 learned2_u learned2_at_build",
    "C 分離器の材料 (一度作れば主に読むだけ)": "clique_graph cut_clique_adj lcgclq_graph vbounds vbounds_impl vbounds_impl_tree vb_impl_added vb_impl_rootx mcf_nets mcf_fc depdrop_aux sms_machines ls_chains cut_int cut_imp cost_norm sep_rows_cache fc_network tree_sep_fc clique_auto clique_sig",
    "D 選び方・適応の状態 (ラウンドごとに書く)": "cutsel_best cutsel_factor cutpar_ad cutpar_w zh_adapt_off sep_adapt sl tab_sig tab_memo tab_memo_mode face_off_loop face_pts sep_pass sep_last_gain path_offset lasso_round hcm_auto nc_rdec nc_path_forced nc_root_fp confcut_fp localcut_gfp sep_local sep_act_override path_collect dom_ready last_cut_lp_secs cut_cont cut_cont_p2",
    "E 手間・数え・診断": "tab_calls tab_tries tab_memo_stats face_secs face_used face_ticks sep_par_cpu gct_st confcut_stats nc_path_stats nc_root_cnt localcut_stats d2_stats d2b_adapt tsd tdd dcd dcut_stats dcut_last_nnz poolsel_stats tc_pool_add tc_pool_born nra_age_tick nca_cut_nnz intvub_dumped debug_x_done bg_cut_rounds confcut_node_added",
    "F 根の流れ・再スタートの判定 (Solver に残す)": "early_restart er_at l63_cut_left rr2_m_left rr2_m_off rr_hist rr_signal root_cut_lb root_lp_iters root_lp_secs root_lp_ticks bigmcyc_in_root cpu0 noinc_rens_done importing know_imp_u lzp",
    "G Solver 全体で共有 (Solver に残し、文脈として借りる)": "p params dom lp queue incumbent start deadline nodes sb_iters rng watch snap pool pool_tid dbg_on parallel_submips",
}
R = json.load(open(sys.argv[1]))
sep = {r["name"]: r for r in R if r["cnt"].get("separation.rs", 0) > 0}
seen = set()
out = ["# separation.rs が触る Solver のフィールド (群ごと)", "", "数は `self.フィールド` などの出現数 (sep = separation.rs、sol = solver.rs、他 = ほかのファイル)。型の印: Rc は Send でない。", ""]
for g, names in G.items():
    ns = names.split()
    out += [f"## {g} ({len(ns)})", "", "| フィールド | 型 | sep | sol | 他 | 定義の行 |", "|---|---|---|---|---|---|"]
    for n in ns:
        r = sep.get(n)
        if r is None:
            sys.exit(f"表にない名前 {n}")
        seen.add(n)
        c = r["cnt"]; s = c.get("separation.rs", 0); v = c.get("solver.rs", 0); o = sum(c.values()) - s - v
        out.append(f"| `{n}` | `{r['ty'][:70].replace('|', '/')}` | {s} | {v} | {o} | solver.rs:{r['line']} |")
    out.append("")
left = sorted(set(sep) - seen)
if left:
    sys.exit(f"群に入っていない名前 {left}")
Path(__file__).with_name("fields_sep.md").write_text("\n".join(out) + "\n")
print("全", len(seen), "個を群に分けた")

"""prelcgyield の集計: res.jsonl (run.py) から PRELCG の回ごと・合計の数と、成果の分布・成果ほぼ 0 で秒を使う問題・成果の大きい問題を出す。
使い方: python analysis/prelcgyield_20261213/summ.py [--json 出力]。
- 回 (`MIP: PRELCG round N`): 予算・使った手間 (ticks。秒の目安は ticks × 1e-9)・P の動き (units・pairs・同値)・衝突から学ぶ探索の衝突と学んだ節
  (長さ 1・2・それ以上)・当てた境界 (0-1 の固定)・新しい組・同値の行・成果 (除いた範囲の重み)。秒は行を読んだ時刻の差 (前の行から)。
- 置き換えのプロービング (`MIP: PRELCG P: probing by the LCG engine`): 調べた列・固定・締め・組・同値・含意の境界・秒・ticks。
- 閉じた (`closed`・`infeasible`)、解 (`MIP-PHASE prelcg_sol`)、主に渡した節 (`carried to the solver: K learned conflicts`)、前処理の秒 (`presolve_end`)。"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
F = r"([-+0-9.eE]+)"
RND = re.compile(r"MIP: PRELCG round (\d+): budget " + F + r" ticks \(probing share " + F + r"\), used " + F + r" \(probing " + F + r", conflict learning " + F +
                 r"\); probing moves (\d+) columns \((\d+) units, (\d+) pairs, (\d+) equivalences\), conflict learning (\d+) conflicts in (\d+) calls \(learned (\d+) units, (\d+) pairs, (\d+) longer\); applied: bounds (\d+) \(0-1 fixed (\d+)\), new pairs (\d+) \(known to the row graph (\d+)\), equivalence rows (\d+); gain " + F)
PRB = re.compile(r"MIP: PRELCG P: probing by the LCG engine: (\d+) of (\d+) binaries probed .*?, (\d+) fixed, (\d+) bounds tightened, (\d+) pairs, (\d+) equivalences, (\d+) implied bounds \(" + F + r"s, ticks " + F + r"\)")
CAR = re.compile(r"MIP: PRELCG: carried to the solver: (\d+) learned conflicts")
CLQ = re.compile(r"MIP: clique extension: (\d+) rows extended, (\d+) nonzeros added.*?\((\d+) edges")


def parse(r):
    o = {"problem": r["problem"], "killed": r.get("killed"), "wall": r.get("wall"), "rounds": [], "probes": [], "closed": None, "sol": False,
         "carried": None, "presolve_secs": None, "clq_edges": None}
    prev_t = 0.0
    for t, l in r.get("lines", []):
        m = RND.search(l)
        if m:
            g = m.groups()
            o["rounds"].append({"round": int(g[0]), "budget": float(g[1]), "used": float(g[3]), "used_p": float(g[4]), "used_c": float(g[5]),
                                "p_cols": int(g[6]), "p_units": int(g[7]), "p_pairs": int(g[8]), "p_equiv": int(g[9]),
                                "conflicts": int(g[10]), "calls": int(g[11]), "learn1": int(g[12]), "learn2": int(g[13]), "learnL": int(g[14]),
                                "bounds": int(g[15]), "fixed01": int(g[16]), "new_pairs": int(g[17]), "known_pairs": int(g[18]), "eq_rows": int(g[19]),
                                "gain": float(g[20]), "secs_since_prev_line": round(t - prev_t, 3)})
        m = PRB.search(l)
        if m:
            g = m.groups()
            o["probes"].append({"probed": int(g[0]), "of": int(g[1]), "fixed": int(g[2]), "tightened": int(g[3]), "pairs": int(g[4]),
                                "equiv": int(g[5]), "implied": int(g[6]), "secs": float(g[7]), "ticks": float(g[8])})
        # summary 行の `closed -` は「閉じていない」。閉じたのは回の行の `closed:` か summary の `closed <段>`。
        if l.startswith("MIP: PRELCG summary:"):
            sm = re.search(r"secs (\S+) rounds (\d+) closed (\S+)", l)
            if sm:
                o["summary_secs"] = float(sm.group(1))
                if sm.group(3) != "-" and o["closed"] is None:
                    o["closed"] = sm.group(3)
        elif "PRELCG" in l and ("closed:" in l or "is infeasible" in l or "proved infeasibility" in l) and o["closed"] is None:
            o["closed"] = "infeasible" if "infeasib" in l else "optimal"
        if l.startswith("MIP-PHASE prelcg_sol"):
            o["sol"] = True
        if l.startswith("MIP-PHASE presolve_end"):
            o["presolve_secs"] = float(l.split()[2])
        m = CAR.search(l)
        if m:
            o["carried"] = int(m.group(1))
        m = CLQ.search(l)
        if m and o["clq_edges"] is None:
            o["clq_edges"] = int(m.group(3))
        prev_t = t
    rs, ps = o["rounds"], o["probes"]
    o["tot"] = {
        "rounds": len(rs), "ticks_rounds": sum(x["used"] for x in rs), "gain": sum(x["gain"] for x in rs),
        "fixed01_rounds": sum(x["fixed01"] for x in rs), "bounds_rounds": sum(x["bounds"] for x in rs), "new_pairs": sum(x["new_pairs"] for x in rs),
        "eq_rows": sum(x["eq_rows"] for x in rs), "conflicts": sum(x["conflicts"] for x in rs),
        "learn1": sum(x["learn1"] for x in rs), "learn2": sum(x["learn2"] for x in rs), "learnL": sum(x["learnL"] for x in rs),
        "p_runs": len(ps), "p_probed": sum(x["probed"] for x in ps), "p_fixed": sum(x["fixed"] for x in ps), "p_tightened": sum(x["tightened"] for x in ps),
        "p_pairs": sum(x["pairs"] for x in ps), "p_equiv": sum(x["equiv"] for x in ps), "p_implied": sum(x["implied"] for x in ps),
        "p_secs": sum(x["secs"] for x in ps), "p_ticks": sum(x["ticks"] for x in ps)}
    tt = o["tot"]
    tt["secs_lcg"] = tt["ticks_rounds"] * 1e-9 + tt["p_secs"]
    return o


def main():
    rows = [json.loads(l) for l in open(D / "res.jsonl") if l.strip()]
    P = [parse(r) for r in rows if r.get("killed") != "fetch_error"]
    out = {"n": len(P), "problems": P}
    print("問題", len(P), "打ち切りの内訳", {k: sum(1 for p in P if p["killed"] == k) for k in {p["killed"] for p in P}})
    hasr = [p for p in P if p["tot"]["rounds"] or p["tot"]["p_runs"]]
    print("PRELCG が回った問題", len(hasr), "回の合計", sum(p["tot"]["rounds"] for p in P), "P の回", sum(p["tot"]["p_runs"] for p in P))
    print("閉じた", [(p["problem"], p["closed"]) for p in P if p["closed"]], "解を見つけた", sum(p["sol"] for p in P))
    # 成果の分布 (回の成果の合計)
    bins = [(0, 1e-9), (1e-9, 0.01), (0.01, 0.1), (0.1, 1), (1, 10), (10, float("inf"))]
    print("成果 (回の合計) の分布:", {f"[{a},{b})": sum(1 for p in hasr if a <= p["tot"]["gain"] < b) for a, b in bins})
    tick_sum = sum(p["tot"]["secs_lcg"] for p in hasr)
    print(f"PRELCG の手間の秒の合計 (回の ticks×1e-9 + P の秒) {tick_sum:.1f}、前処理の秒の合計 {sum(p['presolve_secs'] or 0 for p in P):.1f}")
    zero = [p for p in hasr if p["tot"]["gain"] < 0.01 and p["tot"]["p_fixed"] + p["tot"]["p_tightened"] + p["tot"]["p_equiv"] + p["tot"]["fixed01_rounds"] + p["tot"]["bounds_rounds"] == 0]
    zero.sort(key=lambda p: -p["tot"]["secs_lcg"])
    print(f"成果ほぼ 0 (回の成果 < 0.01 で、固定・締め・同値 0): {len(zero)} 問、手間の秒の合計 {sum(p['tot']['secs_lcg'] for p in zero):.1f}")
    for p in zero[:25]:
        t = p["tot"]
        print(f"  {p['problem']:32s} 秒 {t['secs_lcg']:7.2f} (回 {t['ticks_rounds']*1e-9:6.2f}・P {t['p_secs']:6.2f}) 前処理 {p['presolve_secs'] or -1:7.1f} 組 {t['p_pairs']} 衝突 {t['conflicts']}")
    big = sorted(hasr, key=lambda p: -p["tot"]["gain"])[:20]
    print("成果の大きい問題:")
    for p in big:
        t = p["tot"]
        print(f"  {p['problem']:32s} 成果 {t['gain']:9.3f} 秒 {t['secs_lcg']:7.2f} 固定 {t['fixed01_rounds']}+{t['p_fixed']} 締め {t['bounds_rounds']}+{t['p_tightened']} 同値 {t['eq_rows']}+{t['p_equiv']} 学び {t['learn1']}/{t['learn2']}/{t['learnL']} 閉じ {p['closed']} 解 {p['sol']}")
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()

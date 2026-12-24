"""腕の仕事の一覧を作る。jobs_all.json = 1 度も当たらなかった値をまとめて外した腕 (P58 全問・120 秒)、jobs_off.json = 当たった値を 1 つずつ外した・動かした腕
(値の当たった問題のうち 100 秒以内に解けた軽い順に散らして 6 問 + サブ MIP の多い 3 問、300 秒、種 1)"""
import json
R = [json.loads(l) for l in open("res_base.jsonl")]
T = "ENOMOTO_T_MIP_"; S = "ENOMOTO_T_S6_"; I = "1000000"
ALL = {"ENOMOTO_T_PRESOLVE_EXTRA_ROUNDS_LARGE": "0", S + "HNF": I, "ENOMOTO_T_IPM_GONDZIO_BIG_FLOPS": "0", T + "FJ_MIX_LEAD": "0.5", T + "RENS_RATE": "0.9",
       T + "NOINC_RENS_RATE": "0.4", T + "HEUR_TRIG_WARM_FRAC": "0", T + "PROOF_BB_EVERY": "10", S + "SF025": "2", S + "SFRETRY": "0.25", S + "SFLOW": "0", S + "LS": "1000000000",
       S + "LSHI": "1000000000000000000", T + "MAX_RESTARTS": I, S + "TRENS01": "0"}
json.dump([[r["problem"], 1, 120, "aall", ALL] for r in R], open("jobs_all.json", "w"))
A = {  # 札: (当たりの鍵, 環境変数)
 "ph2par": ("PH2PAR", {T + "CUT_PHASE2_MAXPAR": "1.0001"}), "fillin": ("MAX_FILLIN", {"ENOMOTO_T_MAX_FILLIN": I}), "twoopt": ("TWOOPT_CANDS", {T + "TWOOPT_CANDS": I}),
 "fjt": ("FJ_TOTAL", {S + "FJT": "100000000000"}), "fjs": ("FJ_SINCE", {S + "FJS": "100000000000"}), "lmrow": ("LM_ROWS", {T + "LOCALMIP_SAMPLE_ROWS": I}),
 "lmcol": ("LM_COLS", {T + "LOCALMIP_SAMPLE_COLS": I}), "lmsp": ("LM_SP", {T + "LOCALMIP_SP": "0"}), "lmdep": ("LM_DEPTH", {T + "LOCALMIP_CHAIN_DEPTH": I}),
 "swap": ("SW_ROWS", {T + "LMIP_SWAP_ROWS": I, T + "LMIP_SWAP_COLS": I, T + "LMIP_SWAP_PARTNERS": I}), "lns20": ("LNS20", {S + "LNS20": "1e9"}),
 "rlurk": ("RRC_LURK", {"ENOMOTO_MIP_NOCONST": "rlurk"}), "rstnnz": ("RST_NNZ", {T + "RSTCRIT_NNZ": "0"}), "sfch": ("SFCH05", {S + "SFCH": "1e9"}),
 "sfhalf": ("SFHALF", {S + "SFHALF": "0.25"}), "outmin": ("OUTCOME_MIN_NODES", {T + "SUBMIP_OUTCOME_MIN_NODES": "0"}), "push0": ("IPM_PUSH", {"ENOMOTO_T_IPM_PUSH": "0"}),
 "pushit": ("IPM_PUSH", {"ENOMOTO_T_IPM_PUSH_ITERS": I}), "pushst": ("IPM_PUSH", {"ENOMOTO_T_IPM_PUSH_STALL": I}), "alpha1": ("IPM_ALPHAS", {S + "ALPHA": "1"}),
 "csig0": ("CSIG_A", {T + "CLIQUE_SIG_A": "0"}), "bbinc": ("BB_INC", {T + "BB_EVERY_INC": "10"}), "sb20": ("SB20", {S + "SB20": "0"}), "lnsmin": ("LNS_MIN", {T + "LNS_TIME_MIN": "0"}),
 "lnsfrac": ("LNS_FRAC", {T + "LNS_TIME_FRAC": "0"}), "sr0h": ("SUBFIX_R0", {T + "SUBFIX_RATE0": "0.95"}), "sr0l": ("SUBFIX_R0", {T + "SUBFIX_RATE0": "0.3"}),
 "sfstep": ("SFSTEP", {S + "SFSTEP": "1"}), "sf16": ("SFSTEP", {S + "SF16": "1"}), "mixsl": ("MIX_SLICE", {T + "FJ_MIX_SLICE": "0.4"}), "rrtry": ("RR_TRIES_OBJP", {T + "OBJPROBE_RR_TRIES": "1"}),
 "rrwork": ("RR_TRIES_OBJP", {T + "OBJPROBE_RR_WORK": "1000000000"}), "rhs05": ("RHS05", {S + "RHS05": "0.8"}), "splitg": ("EXTRA_R", {"ENOMOTO_T_PRESOLVE_SPLIT_G": "0"}),
}
t = {r["problem"]: r["result"]["time"] for r in R if r["result"]["status"] == "optimal"}
J = []
for a, (k, env) in A.items():
    use = []
    for r in R:
        for d in r["dyn"].values():
            try: d = json.loads(d)
            except ValueError: continue
            if any(isinstance(d.get(z + k), list) and (d[z + k][4] or a == "splitg") for z in ("m:", "s:")) and r["problem"] in t: use.append(r["problem"])
    use = sorted(set(use), key=lambda p: t[p]); big = [p for p in use if t[p] >= 3] or use
    n = 6; pick = big if len(big) <= n else [big[round(i * (len(big) - 1) / (n - 1))] for i in range(n)]
    for p in dict.fromkeys(pick + ["10teams", "h80x6320d", "neos-860300"]): J.append([p, 1, 300, a, env])
json.dump(J, open("jobs_off.json", "w")); print(len(J), sum(t[j[0]] for j in J) / 4 / 60)

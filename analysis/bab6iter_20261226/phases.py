"""1 反復の内訳を当方 (既定・屑捨て) と HiGHS で段ごとに並べる (lpperiter_20261225 の選別のログから。どれも同じ LP・1 スレッド・計時つき、µs/反復): python3 phases.py <問題> ..."""
import gzip, json, os, re, sys
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/lpperiter_20261225/"
G = [("BTRAN", ["btran(rho_p)"], ["BTRAN"]), ("PRICE", ["price"], ["PRICE"]), ("CHUZR", ["chuzr"], ["CHUZR_DUAL"]), ("比のテスト (CHUZC・BFRT)", ["chuzc1", "bfrt"], ["CHUZC0", "CHUZC1", "CHUZC2", "CHUZC3", "CHUZC4", "CHUZC5"]),
     ("FTRAN 3 本", ["ftran"], ["FTRAN", "FTRAN_BFRT", "FTRAN_DSE"]), ("x_B の更新", ["xb_update"], ["UPDATE_PRIMAL"]), ("DSE の更新", ["dse_update"], ["UPDATE_DSE_WEIGHT"]), ("双対の更新", ["dual_update"], ["UPDATE_DUAL"]),
     ("LU の更新", ["ft_update"], ["UPDATE_FACTOR"]), ("再分解と作り直し", ["refactor"], ["COMPUTE_DUAL", "CORRECT_DUAL", "COMPUTE_PRIMAL", "INVERT", "PERM_WT", "BTRAN_FULL", "PRICE_FULL", "COMPUTE_PR_IFS", "COMPUTE_DU_IFS", "COMPUTE_DU_OBJ", "COLLECT_PR_IFS"])]
S = {(r["p"], r["arm"]): r for r in map(json.loads, open(D + "screen.jsonl"))}
def ours(p, a):
    try: t = gzip.open(f"{D}logs/{p}_{a}.log.gz", "rt").read()
    except FileNotFoundError: return None
    b = max(re.split(r"(?=PROF_PHASES_EXT wall)", t)[1:], key=lambda s: int(re.search(r"iters=(\d+)", s)[1]))
    return {m[1]: float(m[2]) for m in re.finditer(r"^  (\S+)\s+[\d.]+ms\s+[\d.]+% of wall\s+([\d.]+)us/iter", b, re.M)}, re.search(r"xb_alpha_nnz/iter=\S+", b)[0]
for p in sys.argv[1:]:
    o, t, h = ours(p, "ours"), ours(p, "tiny"), S.get((p, "hph"))
    print(f"\n### {p} (反復 " + " / ".join(str(S[(p, a)]["iters"]) if (p, a) in S else "-" for a in ("ours", "tiny", "hph")) + ")、a_q の非零 " + " → ".join(x[1].split("=")[1] for x in (o, t) if x))
    print("\n| 段 | 当方 既定 | 当方 屑捨て | HiGHS | 差 (屑捨て − HiGHS) |\n|---|---:|---:|---:|---:|"); T = [0, 0, 0]
    for n, a, b in G:
        v = [sum(x[0].get(k, 0) for k in a) if x else float("nan") for x in (o, t)] + [1e6 * sum(h["phases"].get(k, 0) for k in b) / h["iters"]]
        T = [x + y for x, y in zip(T, v)]; print(f"| {n} | " + " | ".join(f"{x:.1f}" for x in v) + f" | {v[1]-v[2]:+.1f} |")
    print("| 和 | " + " | ".join(f"{x:.1f}" for x in T) + f" | {T[1]-T[2]:+.1f} |")
    print("| 全体 | " + " | ".join(f"{S[(p, a)]['us']:.1f}" if (p, a) in S else "-" for a in ("ours", "tiny", "hph")) + " | |")

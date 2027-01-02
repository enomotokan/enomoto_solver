"""足す行が既知の解を切らないかの確かめ: python3.13 dbg.py 作業所 並列 札 問題...|@組 → dbg_<札>.jsonl (仕組みは alternate_20261225/dbgsol.py と同じ)
当方の前処理の後の問題を HiGHS で 40 秒まで解き (最適でなくてよい)、その解をデバッグ解として渡す。根の終わりで止め、LP に足した行 (`cut row`) が解を切れば数える。
札に x を入れると負の対照 (検出できることの確かめ)。"""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent; R = D.parents[1]; W = Path(sys.argv[1]); let = sys.argv[3]; OUT = D / f"dbg_{let}.jsonl"
P = [q for p in sys.argv[4:] for q in (json.load(open(D / "sets.json"))[p[1:]] if p[0] == "@" else [p])]
def ours(p, ex, tl):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REORDER="0", **ex)
    try: return subprocess.run([sys.executable, str(R / "analysis/rel240g_20261228/worker.py"), "ours", f"{W}/mps/{p}.mps.gz", str(tl), "1", "1e-4"], capture_output=True, text=True, errors="replace", env=env, timeout=tl + 60)
    except subprocess.TimeoutExpired: return None
def one(p):
    with tempfile.TemporaryDirectory(dir=W) as t:
        f = f"{t}/pre.mps"; ours(p, dict(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=f, ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1"), 60); r = dict(p=p, st="書き出しなし")
        if os.path.exists(f):
            h = highspy.Highs(); [h.setOptionValue(k, v) for k, v in (("output_flag", False), ("threads", 1), ("time_limit", 40.))]; h.readModel(f); h.run(); r["st"] = "HiGHS の解なし"
            if h.getInfo().primal_solution_status == 2:
                lp = h.getLp(); x = [float(round(v)) if i < len(lp.integrality_) and str(lp.integrality_[i]).endswith("kInteger") else v for i, v in enumerate(h.getSolution().col_value)]
                Path(f"{t}/x").write_text("\n".join(map(repr, x)) + "\n")
                q = ours(p, dict(ENOMOTO_MIP_DEBUG_SOL=f"{t}/x", ENOMOTO_MIP_CAPAGG=let, ENOMOTO_MIP_FORMSTAGE="x"), 60); L = q.stderr.splitlines() if q else []
                k = next((i for i, l in enumerate(L) if "solving without presolve" in l), None); r["fallback"] = k is not None; L = L[:k]  # 前処理なしの解き直しは別の空間なので、解を当てても意味がない
                m = [re.search(r"stage capagg.*added \[([^\]]*)\]", l) for l in L]; red = [l for l in L if "reduced objective" in l]
                v = [l for l in L if "cut row" in l and "violated by the debug solution" in l]
                r |= dict(st="照らした" if red and "feasible true" in red[0] else "解が合わない", red=red[:1], rows=sum(int(n) for a in m if a for n in re.findall(r" (\d+)", a[1])), viol=len(v), ex=v[:2])
        with open(OUT, "a") as o: o.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(p, r["st"], r.get("rows"), r.get("viol"), flush=True); return r
with ThreadPoolExecutor(int(sys.argv[2])) as ex: A = list(ex.map(one, P))
B = [r for r in A if r["st"] == "照らした"]; print(f"{let}: {len(A)} 問、照らした {len(B)}、行が出た {sum(r['rows'] > 0 for r in B)}、行 {sum(r['rows'] for r in B)}、解を切った問題 {[r['p'] for r in B if r['viol']]}")

"""HiGHS に最適解を最初から与えて解く (解探しの運を除いて木の大きさを見る): python3 highs_sol.py <問題> <スレッド> <種> <秒> [オプション=値 ...]
解は sols/<問題>.json (なければ 1 回解いて作る)。結果を res.jsonl に足す"""
import json, sys, time
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent; p, th, sd, tl, *ex = sys.argv[1:]
f = D / "sols" / f"{p}.json"; f.parent.mkdir(exist_ok=True)
def new(seed):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", int(th)); h.setOptionValue("random_seed", int(seed)); h.setOptionValue("time_limit", float(tl))
    h.readModel(str(D.parents[1] / f".miplib_cache/{p}.mps")); return h
if not f.exists():
    h = new(3); h.run(); assert h.getModelStatus() == highspy.HighsModelStatus.kOptimal
    f.write_text(json.dumps([round(v, 9) for v in h.getSolution().col_value]))
h = new(sd)
for e in ex:
    k, v = e.split("=", 1); t = h.getOptionValue(k)[1]
    h.setOptionValue(k, v == "true" if isinstance(t, bool) else type(t)(v))
L = D / "logs" / f"highs_sol{''.join('_' + e for e in ex)}_{p}_t{th}_s{sd}.log"; h.setOptionValue("log_file", str(L)); h.setOptionValue("log_to_console", False); h.setOptionValue("output_flag", True)
s = highspy.HighsSolution(); s.col_value = json.loads(f.read_text()); h.setSolution(s)
t0 = time.time(); h.run(); i = h.getInfo()
r = dict(tag="highs_sol" + "".join("," + e for e in ex), problem=p, threads=int(th), seed=int(sd), tl=float(tl), who="highs", env=ex, result=dict(status=h.modelStatusToString(h.getModelStatus()), objective=i.objective_function_value, time=time.time() - t0, nodes=i.mip_node_count, lp_iters=i.simplex_iteration_count))
open(D / "res.jsonl", "a").write(json.dumps(r) + "\n"); print(r["tag"], p, th, sd, r["result"]["status"], round(r["result"]["time"], 1), i.mip_node_count, flush=True)

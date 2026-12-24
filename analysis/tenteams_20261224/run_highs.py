"""HiGHS (highspy) で 10teams を種を変えて解く。python3 run_highs.py 種の数 秒 並列 > res_highs.jsonl"""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
MPS = Path(__file__).resolve().parents[2] / ".miplib_cache" / "10teams.mps"
SRC = """
import highspy, json, sys, time
h = highspy.Highs(); h.setOptionValue("output_flag", True); h.setOptionValue("log_to_console", False); h.setOptionValue("log_file", sys.argv[4])
h.setOptionValue("threads", 1); h.setOptionValue("random_seed", int(sys.argv[2])); h.setOptionValue("time_limit", float(sys.argv[3])); h.setOptionValue("mip_rel_gap", 0.0)
h.readModel(sys.argv[1]); t = time.time(); h.run(); i = h.getInfo()
print(json.dumps({"ver": h.version(), "seed": int(sys.argv[2]), "status": str(h.getModelStatus()), "time": time.time() - t, "nodes": i.mip_node_count, "obj": i.objective_function_value}))
"""
def run(s):
    log = f"/tmp/highs10_{s}.log"; Path(log).unlink(missing_ok=True)
    r = json.loads(subprocess.run([sys.executable, "-c", SRC, str(MPS), str(s), sys.argv[2], log], capture_output=True, text=True).stdout.strip().splitlines()[-1])
    r["best"] = [l.strip()[:110] for l in open(log) if "924 " in l and l.strip()[:1].isalpha()][:1]
    return r
with ThreadPoolExecutor(int(sys.argv[3])) as ex:
    for r in ex.map(run, range(1, int(sys.argv[1]) + 1)): print(json.dumps(r), flush=True)

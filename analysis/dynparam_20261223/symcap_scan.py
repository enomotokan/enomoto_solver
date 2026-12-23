"""候補 W (symcap.md): 対称性の検出の上限を x0.5・x1・x2・x10 にして、検出ごとの生成元・止めた理由・手間を数える。
python3 symcap_scan.py 出力.jsonl [並べる数]。求解は、主の検出の行が出た所で止める (自分で始めた子だけ)。手間の上限で止まるので、並べて回しても数は同じ
(時間の安全網は上限の倍率と一緒に広げる)。検出の並びは front (前処理の頭)・comp (成分)・main (主)・row (G_row)。"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]
sys.path.insert(0, str(R / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = Path(sys.argv[1]); NP = int(sys.argv[2]) if len(sys.argv) > 2 else 4
P = [x[0] for x in json.load(open(D / "jobs_dc.json"))]
M = {"def": 1, "half": 0.5, "dbl": 2, "x10": 10}
FR = {"fr25": "0.25", "fr100": "1.0"}  # SYMPRE_PROBE_FRAC だけを変える腕 (3 つ目の引数に frac を付けたとき、上限に当たった問題だけ)
if sys.argv[3:] == ["frac"]:
    M = dict.fromkeys(FR, 1); P = "10teams air03 blp-ar98 h80x6320d mzzv42z neos-827175 neos-860300 neos-960392 neos8 ns1116954 nw04 physiciansched6-2".split()
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(R / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1")
lock = threading.Lock()
PR = re.compile(r"SYMPRE probe: (\d+) cells, (\d+) done as orbits, (\d+) probes, (\d+) generators \(([\d.]+)s(, stopped)?")
DS = re.compile(r"deep search: stopped by (\w+), (\d+) cells, (\d+) tries, (\d+) generators after (\d+) of the probe, work (\d+) \(left (\d+)\), log work (\d+) \(left (\d+)\), ([\d.]+)s")
def run(a):
    p, arm = a; m = M[arm]; env = dict(env0)
    if m != 1:
        env.update(ENOMOTO_T_MIP_PRESOLVE_WORK_SYM=str(2.5e7 * m), ENOMOTO_T_MIP_PRESOLVE_WORK_SYM_LOG=str(1.3e8 * m), ENOMOTO_T_MIP_SYM_TRIES=str(int(2000 * m)), ENOMOTO_T_MIP_SYM_TIME=str(0.3 * max(m, 1)))
    if arm in FR: env["ENOMOTO_T_MIP_SYMPRE_PROBE_FRAC"] = FR[arm]
    mps = rb.fetch(p, R / ".miplib_cache")
    pr = subprocess.Popen([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "120", "--threads", "1"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
    det, cur, end = [], None, "eof"
    for l in pr.stderr:
        if "MIP: symmetry: refinement " in l and "work" in l:
            cur = {"refine": l.split("work ")[1].split()[0]}; det.append(cur)
        elif cur is not None and (g := PR.search(l)):
            cur["probe"] = dict(zip(("cells", "done", "probes", "gens", "s", "stopped"), [int(x) for x in g.groups()[:4]] + [float(g[5]), bool(g[6])]))
        elif cur is not None and (g := DS.search(l)):
            cur["deep"] = dict(zip(("stop", "cells", "tries", "gens", "gens0", "work", "wleft", "lwork", "lleft", "s"), [g[1]] + [int(x) for x in g.groups()[1:9]] + [float(g[10])]))
        elif "PRELCG F: symmetry detected at the front" in l:
            if cur is not None: cur["phase"] = "front"
        elif "SYMSIGN true" in l: cur = None; det.append({"phase": "MAINMARK"})
        elif "G_row for the heuristic" in l:
            if cur is not None: cur["phase"] = "row"
            det.append({"phase": "ROWSUM", "text": l.strip()[5:]})
        elif re.search(r"MIP: symmetry: (none|\d+ generators)", l):
            det.append({"phase": "FINAL", "text": l.strip()[15:]}); end = "sym"; break
    pr.kill(); pr.wait()
    with lock, open(OUT, "a") as f: f.write(json.dumps({"problem": p, "arm": arm, "end": end, "det": det}) + "\n")
    return p, arm, end
with ThreadPoolExecutor(NP) as ex:
    for r in ex.map(run, [(p, a) for p in P for a in M if (p, a) not in done]): print(*r, flush=True)

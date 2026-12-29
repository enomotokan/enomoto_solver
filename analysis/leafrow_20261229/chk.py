"""影の溜めに入れた元の行が、既知の最適解を切らないかの確かめ。HiGHS の解をデバッグ解にし、前処理なし (列の並びをそろえる) で当方を回す。
使い方: python3 analysis/leafrow_20261229/chk.py 問題 [...]  → chk.jsonl (chk = [確かめた行, 解が破った行])"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
import highspy  # noqa: E402
for p in sys.argv[1:]:
    mps = rb.fetch(p, Path(os.environ["CACHE"]))
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 4); h.setOptionValue("time_limit", 120.0); h.setOptionValue("mip_rel_gap", 0.0)
    h.readModel(str(mps)); h.run()
    x, z, st = list(h.getSolution().col_value), h.getInfo().objective_function_value, h.modelStatusToString(h.getModelStatus())
    f = Path(tempfile.mkdtemp()) / "sol"
    it = h.getLp().integrality_
    # 当方の読み込みと列の並びが違う問題 (neos17・binkar10_1) があるので、名前で当方の並びに直す
    pos = {c: j for j, c in enumerate(h.getLp().col_names_)}
    sys.path.insert(0, str(WT / "python"))
    from enomoto_solver import benchmark_highs as bh
    ordr = [pos[c] for c in rb._read_our_model_compat(bh, mps)[3]]
    x, it = [x[j] for j in ordr], [it[j] for j in ordr] if len(it) else it
    f.write_text("\n".join(repr(float(round(v)) if j < len(it) and it[j] == highspy.HighsVarType.kInteger else v) for j, v in enumerate(x)) + "\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(**({"ENOMOTO_MIP_LEAFROW": "1", "ENOMOTO_MIP_LOG": "1"} if os.environ.get("PROTO") else {"ENOMOTO_MIP_DEBUG_LEAFROW": "1"}), ENOMOTO_MIP_LINLEARN_CHECK="1", ENOMOTO_MIP_NO_PRESOLVE="1", ENOMOTO_MIP_DEBUG_SOL=str(f), **{k: "0" for k in os.environ.get("OFFS", "").split()}, OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"))
    q = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "60", "--threads", "4"], cwd=WT, env=env, capture_output=True, text=True)
    g = [json.loads(m) for m in re.findall(r"LEAFROW: (\{.*\})", q.stderr)]
    row = {"problem": p, "highs": [st, z], "set": re.findall(r"LINLEARN_CHECK: debug.*|MIP_DEBUG_SOL.*", q.stderr)[:2], "chk": [sum(r["chk"][i] for r in g) for i in (0, 1)], "proto": {k: sum(json.loads(m)[k] for m in re.findall(r"LEAFROWS: (\{.*\})", q.stderr)) for k in ("new", "conflicts", "tightened", "dropped")} if os.environ.get("PROTO") else None, "alarms": [q.stderr.count("leaf row cuts off"), q.stderr.count("cuts off")], "checked": re.findall(r"LINLEARN_CHECK: checked (\d+) bad (\d+)", q.stderr)[-1:], "bad_sol": sum(r["bad_sol"] for r in g), "sc": sum(sum(map(sum, r["sc"])) for r in g), "res": json.loads(q.stdout.strip().splitlines()[-1]).get("objective") if q.stdout.strip() else None}
    with open(D / "chk.jsonl", "a") as o:
        o.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(row, flush=True)

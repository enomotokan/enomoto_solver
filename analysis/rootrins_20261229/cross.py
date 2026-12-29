"""書き出したサブ MIP を双方で解く: python3 cross.py 仕事.json 出力.jsonl [並列の数 3]
仕事 = [[項目名, MPS, 打ち切り値か null, 腕, 種, 秒], ...]。どれも 1T。
腕: H = HiGHS を solveSubMip と同じ設定で (as_submip.patch、ノード 200)。H0 = 入れ子を切る (RENS・RINS・被約費用を呼ばない)。
    O = 当方のサブ MIP の形 (ENOMOTO_MIP_DEBUG_AS_SUBMIP=1、ノード 500)。O:<文字> = O に ENOMOTO_MIP_NESTHS=<文字>。
結果に最初の解の秒 (first)・値・ノード・終わり方を書く。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
RR = Path(os.environ["RR"]); R = Path(__file__).resolve().parents[2]; V = Path(os.environ.get("VER", R))
jobs = json.load(open(sys.argv[1])); out = Path(sys.argv[2]); n = int(sys.argv[3]) if len(sys.argv) > 3 else 3
key = lambda j: (j[0], j[2] is None, j[3], j[4])  # noqa: E731
done = {(r["item"], r["cut"] is None, r["arm"], r["seed"]) for r in map(json.loads, open(out))} if out.exists() else set()
(RR / "xlog").mkdir(exist_ok=True)
def one(j):
    item, mps, cut, arm, seed, tl = j
    env = {k: v for k, v in os.environ.items() if k != "RR" and not k.startswith(("ENOMOTO_", "HIGHS_"))}; env["OPENBLAS_NUM_THREADS"] = "1"; t0 = time.time()
    if arm[0] == "H":
        env.update(HIGHS_AS_SUBMIP="1", HIGHS_SUBDIAG="1")
        if arm == "H0": env["NONEST"] = "1"
        p = subprocess.run([str(RR / "h/hdrv"), mps, str(tl), str(seed), "-" if cut is None else repr(cut), "200", "1"], env=env, capture_output=True, text=True, cwd="/")
        m = re.search(r"^RESULT status (.*) obj (\S+) bound (\S+) nodes (\S+) time (\S+)", p.stdout, re.M)
        s = re.search(r"SUBDIAG sol depth 1 t (\S+)", p.stderr)
        r = dict(status=m[1], obj=float(m[2]), nodes=int(m[4]), time=float(m[5]), first=float(s[1]) if s else None) if m else dict(status="crash")
        if r.get("obj") is not None and abs(r["obj"]) > 1e29: r["obj"] = None
    else:
        env.update(PYTHONPATH=str(V / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_DEBUG_AS_SUBMIP="1", ENOMOTO_MIP_SUBMIP_VERBOSE="1", ENOMOTO_MIP_NODE_LIMIT="500")
        if ":" in arm: env["ENOMOTO_MIP_NESTHS"] = arm.split(":")[1]
        if cut is not None: env["ENOMOTO_MIP_CUTOFF"] = repr(cut)
        p = subprocess.run([sys.executable, str(V / "analysis/rel240g_20261228/worker.py"), "ours", mps, str(tl), "1", "1e-4"], env=env, capture_output=True, text=True, cwd="/")
        L = [x for x in p.stdout.splitlines() if x.startswith("{")]; q = json.loads(L[-1]) if L else None
        r = dict(status=q["status"], obj=q["objective"], nodes=q["nodes"], time=q["time"], first=q["first"]) if q else dict(status="crash")
    (RR / "xlog" / f"{item}_{'n' if cut is None else 'c'}_{arm.replace(':', '-')}_{seed}.log").write_text(p.stdout + "\n" + p.stderr)
    with open(out, "a") as f: f.write(json.dumps(dict(item=item, cut=cut, arm=arm, seed=seed, tl=tl, **r)) + "\n")
    print(item, "nocut" if cut is None else f"{cut:.6g}", arm, seed, r, flush=True)
with ThreadPoolExecutor(n) as ex: list(ex.map(one, [j for j in jobs if key(j) not in done]))

"""neos-911970 の条件を 1 つずつそろえる: python3 arms.py <scratch> <版の置き場> <種の並び> <腕の並び> [書き出し先]。結果は arms.jsonl、ログは logs/arm_<腕>_s<種>.log.gz。1T・300 秒
腕の名前 = 解き手 (h = HiGHS 計測用、o = 当方) + 条件の文字: s = 最適解を渡す、r = 再スタートなし、c = 木での分離なし、d = 根のサブ MIP などの解探しなし (h は mip_heuristic_effort=0、o は無し)、
H = HiGHS の (最適解つき・再スタートなしの) 根のカットを行として足した式を解く、O = 当方の同じもの"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; S, V, seeds, arms = sys.argv[1:5]; O = D / (sys.argv[5] if len(sys.argv) > 5 else "arms.jsonl"); P = "neos-911970"
done = {(r["a"], r["s"]) for r in map(json.loads, open(O))} if O.exists() else set()
base = {k: v for k, v in os.environ.items() if not k.startswith(("ENOMOTO_", "HIGHS_"))} | {"OPENBLAS_NUM_THREADS": "1"}
for s in seeds.split(","):
    for a in arms.split(","):
        if (a, int(s)) in done: continue
        w, c = a[0], a[1:].split("_")[0]; f = M / f".miplib_cache/{P}.mps"; e = dict(base)
        if "H" in c: f = Path(S) / f"mymps/n911H_s{s}.cuts.mps"
        if "O" in c: f = Path(S) / f"mymps/n911O_s{s}.cuts.mps"
        if w == "h":
            C = [S + "/hdrv/hrun", str(f), f"random_seed={s}", "time_limit=300", "mip_rel_gap=1e-4"]
            if "s" in c: e["SOL"] = S + "/n911.sol"
            if "r" in c: C.append("mip_allow_restart=false")
            if "c" in c: C.append("mip_allow_cut_separation_at_nodes=false")
            if "d" in c: C.append("mip_heuristic_effort=0")
            if a.endswith("_dump"): e["HIGHS_ROOTLP_DUMP"] = S + f"/mymps/n911H_s{s}"
            e["HIGHS_TREEDIAG"] = "1"
        else:
            C = [sys.executable, "-u", str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "300", "--threads", "1"]
            e |= dict(PYTHONPATH=V, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=s)
            if "s" in c: e["ENOMOTO_MIP_START_FILE"] = S + "/n911.sol"
            if "r" in c: e["ENOMOTO_MIP_NO_RESTART"] = "1"
            if "c" in c: e["ENOMOTO_MIP_NO_TREE_SEP"] = "1"
        for kv in filter(None, os.environ.get("ARM_ENV", "").split()): k, v = kv.split("=", 1); e[k] = v
        t = time.time(); x = subprocess.run(C, env=e, capture_output=True, text=True, errors="replace"); T = x.stdout + "\n" + x.stderr
        gzip.open(D / "logs" / f"arm_{a}_s{s}.log.gz", "wt").write(T)
        if w == "h":
            m = re.search(r"RESULT (.+) obj (\S+) bound (\S+) nodes (\d+) time (\S+)", T); r = dict(st=m[1], obj=float(m[2]), bd=float(m[3]), nd=int(m[4]), t=float(m[5])) if m else dict(st="crash")
            # 木に入る時の下界: 最初にノード数が 1 以上になる前の行の BestBound
            L = [l.split() for l in T.splitlines() if re.match(r"^ *(?:[A-Za-z] )? *\d+ +\d+ +\d+ +[\d.]+% ", l)]
            rb = [q[-9] for q in L]
            r["root"] = next((re.search(r"% +(\S+)", l)[1] for l in reversed([l for l in T.splitlines() if re.match(r"^ *(?:[A-Za-z] )? *0 +\d+ +\d+ +[\d.]+% ", l)])), None)
        else:
            m = [json.loads(l) for l in T.splitlines() if l.startswith("{") and '"status"' in l]; m = m[-1] if m else {}
            q = re.findall(r"cut loop done: .*obj \S+ -> (\S+)", T)
            r = dict(st=m.get("status"), obj=m.get("objective"), bd=m.get("bound"), nd=m.get("nodes"), t=m.get("time"), root=q[:3])
        with open(O, "a") as g: g.write(json.dumps(dict(a=a, s=int(s), **r)) + "\n")
        print(a, s, r, flush=True)

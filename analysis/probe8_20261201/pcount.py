"""PRB_RESUME で前処理が変わる P の問題を数える: python pcount.py → pcount.jsonl。
P の 58 問を 1・4 スレッド × {def, res (ENOMOTO_MIP_PRB_RESUME=1)} で、前処理の後に終える診断 (ENOMOTO_MIP_MCF_REPAIR_DIAG=x、根の前処理の後の問題で
網の検出をして終える) をつけて解き、プロービングの行 (`N of M binaries probed`) と前処理の結果 (`Presolve: ... -> R rows, C columns`) を集める。
再スタートの後のプロービングは見ない (根の前処理だけ)。既にある (問題, スレッド, 札) は飛ばす。1 問 600 秒で打ち切る。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = D.parents[1]
sys.path.insert(0, str(R / "analysis/cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
OUT = D / "pcount.jsonl"
CODE = """
import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
_, lp = bh._load_lp(Path(sys.argv[1]))
m, _, _ = bh._build_our_model(lp)
m.solve(None, False, 600, None, None, int(sys.argv[2]), True)
"""
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l); done.add((r["problem"], r["threads"], r["tag"]))
for p in PROBS:
    for th in (1, 4):
        for tag, extra in (("def", {}), ("res", {"ENOMOTO_MIP_PRB_RESUME": "1"})):
            if (p, th, tag) in done:
                continue
            f = R / ".miplib_cache" / f"{p}.mps"
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_THREADS=str(th), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_MCF_REPAIR_DIAG="x", **extra)
            try:
                o = subprocess.run([sys.executable, "-c", CODE, str(f), str(th)], env=env, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600).stdout.decode(errors="replace")
            except subprocess.TimeoutExpired:
                o = "TIMEOUT"
            probes = [tuple(map(int, m)) for m in re.findall(r"probing: (\d+) of (\d+) binaries probed \(\d+ passes\), (\d+) fixed, (\d+) bounds tightened", o)]
            pres = re.findall(r"Presolve: .*-> (\d+) rows, (\d+) columns \(([\d.]+)s\)", o)
            rec = {"problem": p, "threads": th, "tag": tag, "probes": probes, "presolve": pres[-1] if pres else None,
                   "diag": bool(re.search(r"MCF REPAIR DIAG", o)), "timeout": o == "TIMEOUT"}
            with open(OUT, "a") as fo:
                fo.write(json.dumps(rec) + "\n")
            print(p, th, tag, rec["presolve"], probes, flush=True)

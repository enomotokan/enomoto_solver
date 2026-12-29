"""packlcg の数え。1 問ずつ直列に解き、標準エラーの PACKLCG: の行と結果を OUT に 1 行ずつ足す (同じ組は飛ばす)。
使い方: python3 run.py 出力.jsonl 問題:スレッド:秒:種:腕 ...   (問題は 名前,名前 か all35・obj6)
腕: off = 札なし、base = 元の版 (環境変数 BASE にその版の PYTHONPATH)、sh = 影の数え、core = 影の数え + 下界を上げる役 (ENOMOTO_MIP_CORE2=14eh)、solo = 影の数え + 役だけ (1sehv、1 スレッドで使う)、lim = 影の数え + 問題に h <= L (lim5)。
計測の間は <git dir>/measuring に印を置く (scripts/push_checked.sh・build_checked.sh がこれを見て止まる)。"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; OUT = D / sys.argv[1]
ALL = "bppc4-08 neos-911970 co-100 ns1644855 neos-3216931-puriri brazil3 satellites2-60-fs 30n20b8 academictimetablesmall assign1-5-8 atlanta-ip bab2 bab6 csched007 csched008 gmu-35-40 mzzv11 neos-1456979 neos-5195221-niemur net12 ns1830653 peg-solitaire-a3 physiciansched3-3 piperout-08 piperout-27 qnet1 rococoB10-011000 rococoC10-001000 s100 s250r10 satellites2-40 sing326 sing44 supportcase18 supportcase33".split()
SETS = {"all35": ALL, "obj6": "bppc4-08 neos-911970 bppc6-02 bppc6-06 bppc8-02 bppc8-09".split()}
ARMS = {"off": {}, "base": {}, "sh": {"ENOMOTO_MIP_DEBUG_PACKLCG": "1"}, "core": {"ENOMOTO_MIP_DEBUG_PACKLCG": "1", "ENOMOTO_MIP_CORE2": "14eh"},
        "solo": {"ENOMOTO_MIP_DEBUG_PACKLCG": "1", "ENOMOTO_MIP_CORE2": "1sehv"}}
ARMS["lim"] = ARMS["sh"]  # 問題に h <= L を足す (README 3.1)
LIM = {"bppc4-08": 52, "bppc6-02": 109, "bppc6-06": 201, "bppc8-02": 506, "bppc8-09": 447}
SETS["lim5"] = list(LIM)
done = {tuple(json.loads(l)["key"]) for l in OUT.read_text().splitlines()} if OUT.exists() else set()
git = lambda *a: subprocess.run(["git", *a], cwd=WT, capture_output=True, text=True).stdout.strip()  # noqa: E731
commit = git("rev-parse", "--short", "HEAD"); mark = Path(git("rev-parse", "--absolute-git-dir")) / "measuring"
mark.write_text(f"pid {os.getpid()}\nwhat packlcg {' '.join(sys.argv[1:])}\n")
try:
    for a in sys.argv[2:]:
        ps, th, tl, seed, arm = a.split(":")
        for p in SETS.get(ps, ps.split(",")):
            key = (p, int(th), float(tl), int(seed), arm)
            if key in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ARMS[arm], ENOMOTO_T_MIP_SEED=seed, OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ["BASE"] if arm == "base" else str(WT / "python"))
            mps = WT / ".miplib_cache" / f"{p}.mps"
            if arm == "lim":
                x = mps.read_text(errors="replace"); assert x.count("\nENDATA") == 1
                mps = Path(tempfile.gettempdir()) / f"packlcg_{p}_{LIM[p]}.mps"; mps.write_text(x.replace("\nENDATA", f"\n UP bnd       h                              {LIM[p]}\nENDATA"))
            t0 = time.time()
            try:
                q = subprocess.run([sys.executable, str(WT / "analysis/rel240g_20261228/worker.py"), "ours", str(mps), tl, th, "1e-4"], cwd="/", env=env, capture_output=True, text=True, errors="replace", timeout=float(tl) * 3 + 300)
                out, err, rc = q.stdout, q.stderr, q.returncode
            except subprocess.TimeoutExpired as e:
                out, err, rc = "", (e.stderr or b"").decode("utf-8", "replace"), "timeout"
            L = out.strip().splitlines()
            row = {"key": key, "commit": commit, "rc": rc, "wall": round(time.time() - t0, 1), "res": json.loads(L[-1]) if L and L[-1].startswith("{") else None,
                   "pack": [json.loads(m) for m in re.findall(r"PACKLCG: (\{.*\})", err)], "det": re.findall(r"PACKLCG: detect (.*)", err)[:3], "core2": [s[:300] for s in err.splitlines() if re.search(r"CORE2: (build|not app|start|solo|end)", s)][:8], "err": [s[:300] for s in err.splitlines() if "panicked" in s][:3]}
            with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
            r = row["res"] or {}
            print(p, arm, f"s{seed}", rc, row["wall"], r.get("status"), r.get("objective"), r.get("bound"), r.get("nodes"), "行", len(row["pack"]), "sc", [sum(q["sc"][t] for q in row["pack"]) for t in range(5)], "bad", sum(q["bad_sol"] for q in row["pack"]), row["err"], flush=True)
finally:
    mark.unlink(missing_ok=True)

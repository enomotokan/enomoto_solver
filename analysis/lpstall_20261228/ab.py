"""直列 1T の時間の比べ (並べ替え、ENOMOTO_MIP_REORDER=0): python3 ab.py <版> <出力.jsonl> <上限秒> <並べ替え 1,2> <問題,…> <腕=NAME=値+NAME=値 …>
並べ替え 0 は元の並び。スレッド数は環境変数 TH (既定 1、出力の jsonl はスレッド数ごとに分ける)。続きから回す。腕の順は (問題, 並べ替え) ごとに入れ替える。計測中の印を置く"""
import atexit, gzip, json, os, re, signal, subprocess, sys, tempfile
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; V, O, TL = sys.argv[1], Path(sys.argv[2]), float(sys.argv[3]); Q = sys.argv[4].split(","); P = sys.argv[5].split(",")
ARM = [(a.split("=", 1)[0], dict(x.split("=") for x in a.split("=", 1)[1].split("+") if x)) for a in sys.argv[6:]]
TH = os.environ.get("TH", "1"); M = R / ".git/measuring"
if M.exists(): sys.exit("ほかの計測中")
M.write_text(f"pid {os.getpid()}\nwhat lpstall ab\n"); atexit.register(lambda: M.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
done = {(r["p"], r["q"], r["arm"], r["tl"]) for r in map(json.loads, open(O))} if O.exists() else set(); (D / "logs/ab").mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as T:
    for q in Q:
        for i, p in enumerate(P):
            m = f"{T}/p.mps" if q != "0" else str(R / f".miplib_cache/{p}.mps"); made = q == "0"
            for a, e in (ARM if (i + int(q)) % 2 else ARM[::-1]):
                if (p, q, a, TL) in done: continue
                if not made: subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(R / f".miplib_cache/{p}.mps"), m, q], check=True, stdout=subprocess.DEVNULL); made = True
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(PYTHONPATH=V + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_DIAG_LPLONG="1", ENOMOTO_DIAG_RETRYEXT="1", ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_LPSCALE_LOG="1", ENOMOTO_T_MIP_SEED="1") | e
                try: t = subprocess.run([sys.executable, V + "/scripts/run_miplib_benchmark.py", "--worker-ours", m, "--time-limit", str(TL), "--threads", TH], env=env, cwd="/", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=TL + 120).stdout
                except subprocess.TimeoutExpired: t = ""
                j = next((json.loads(l) for l in t.split("\n")[::-1] if l.startswith('{"status"')), {"status": "killed"})
                fl = [(int(x), float(y)) for x, y in re.findall(r"^LPFLIP m \d+ cols \d+ iters (\d+) secs ([\d.]+)", t, re.M)]
                r = dict(p=p, q=q, arm=a, tl=TL, status=j["status"], time=j.get("time"), nodes=j.get("nodes"), obj=j.get("objective"), bound=j.get("bound"), root_bound=j.get("root_bound"), flips=len(fl), r8_flip=t.count("RANGE8 flip"), r8_back=t.count("RANGE8: "), r8_primal=t.count("RANGE8 primal"), flip_it=sum(x for x, _ in fl), flip_s=round(sum(y for _, y in fl), 1), rx=len(re.findall(r"^RETRYEXT", t, re.M)), th=int(TH), mid=len(re.findall(r"^LPSCALE_MID", t, re.M)), heavy=len(re.findall(r"^LPSCALE: heavy", t, re.M)))
                gzip.open(D / f"logs/ab/{p}_{q}_{a}{"" if TH == "1" else "_t" + TH}.log.gz", "wt").write("\n".join(l for l in t.split("\n") if re.match(r"RANGE8|RETRYEXT|LP(LONG|FLIP|RETRY|RANGE|SCALE)|MIP: (cut (round \d+: \d+ cuts|loop done)|root LP)|\{|RANGECHK", l)))
                open(O, "a").write(json.dumps(r) + "\n"); print(r, flush=True)

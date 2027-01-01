"""前の版を 2 つの腕にした対照つきの秒の比べ: python3 aa.py <出力.jsonl> <前,後> <回数> <問題.mps(.gz)…> (直列、回ごとに順を回す、1T)。版は /home/user/es_v/<版>/python。"""
import atexit, json, os, statistics as S, subprocess, sys
from pathlib import Path
OUT, (B, N), K, PR = Path(sys.argv[1]), sys.argv[2].split(","), int(sys.argv[3]), sys.argv[4:]
W = '''import sys, time, json, enomoto_solver as e
M = e.Model(); M.readModel(sys.argv[1]); t = time.perf_counter(); s = M.solve(threads=1, time_limit=300.0, log=False, seed=1); print("RES " + json.dumps([time.perf_counter() - t, s.status, repr(s.objective), s.nodes]))'''
MK = Path(subprocess.run(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MK.write_text(f"pid {os.getpid()}\nwhat memlp aa\n"); atexit.register(lambda: MK.unlink(missing_ok=True))
E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; ARMS = [("前1", B), ("後", N), ("前2", B)]; g = {}
for i in range(K):
    for p in PR:
        for a, v in ARMS[i % 3:] + ARMS[:i % 3]:
            r = json.loads(subprocess.run([sys.executable, "-c", W, p], env=dict(E, OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=f"/home/user/es_v/{v}/python"), capture_output=True, text=True, cwd="/").stdout.split("RES ")[1])
            g.setdefault((p, a), []).append(r); open(OUT, "a").write(json.dumps([p, a, v, i, *r]) + "\n")
for p in PR:
    x, y, z = ([r[0] for r in g[p, a]] for a, _ in ARMS); same = len({tuple(r[1:]) for a, _ in ARMS for r in g[p, a]}) == 1
    print(Path(p).name, "一致" if same else "違う", *(f"{n} 中央値 {S.median(v):.3f} 最小 {min(v):.3f};" for n, v in (("前1", x), ("後", y), ("前2", z))), f"後/前 中央値 {S.median(y) / S.median(x + z):.3f} 最小 {min(y) / min(x + z):.3f} | A/A 中央値 {S.median(z) / S.median(x):.3f} 最小 {min(z) / min(x):.3f}")
print("終わり")

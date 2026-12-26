"""POOLBACK の `a` が最初の根で働く問題の数え (1T 種 1、`aw`)。根のループが終わったら止める。秒は比べないので並列で回す。
python3 count.py 作業木 並列数 → count.jsonl (済みは飛ばす)。python3 count.py sum で集計"""
import glob, json, os, re, signal, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; OUT = D / "count.jsonl"; LOCK = threading.Lock()
P58 = json.loads((R / "analysis/lcggain_20261208/p58.json").read_text()); P240 = (R / "analysis/rowsymh_20261210/probs240.txt").read_text().split()
def path(p): return next(iter(glob.glob(f"{R}/.miplib_cache/{p}.mps*")), None)
def one(p):
    f = path(p); rec = dict(p=p)
    if f is None: rec["end"] = "ファイルなし"
    else:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{sys.argv[1]}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_POOLBACK="aw")
        q = subprocess.Popen([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "600", "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
        kill = lambda: q.poll() is None and os.killpg(q.pid, signal.SIGKILL)
        t = threading.Timer(420, kill); t.start(); rec["end"] = "ループの終わりの行なし"; back = 0
        for l in q.stdout:
            if "LP with" in l and "POOLBACK a:" in l: back += 1
            if m := re.search(r"POOLBACK a: restarts (\d+) stop \((.*?)\): (\d+) rounds, (\d+) cuts, obj (\S+) -> (\S+), (\d+) LP iters, work (\S+) of the limit (\S+), LP rows (\d+)", l):
                rec.update(why=m[2], rounds=int(m[3]), cuts=int(m[4]), z0=float(m[5]), z1=float(m[6]), work=float(m[8]), limit=float(m[9]), rows=int(m[10]), back=back)
            if m := re.search(r"cut loop done: (\d+) cuts added.*obj (\S+) -> (\S+)", l):
                rec.update(end="ok", added=int(m[1]), lp0=float(m[2])); break
        kill(); t.cancel(); q.stdout.close(); q.wait()
    with LOCK: open(OUT, "a").write(json.dumps(rec, ensure_ascii=False) + "\n"); print(rec, flush=True)
def summ():
    C = {r["p"]: r for r in map(json.loads, open(OUT))}
    for nm, L in (("P58", P58), ("240 問", P240)):
        v = [C[p] for p in L if p in C]; f = [r for r in v if r.get("rounds")]
        g = {r["p"]: (r["z1"] - r["z0"]) / max(abs(r["z0"] - r["lp0"]), 1e-9 * max(abs(r["z0"]), 1)) for r in f}
        print(f"{nm}: 数えた {len(v)}/{len(L)}、根のループの終わりまで {sum(r['end'] == 'ok' for r in v)}、カットを戻した {len(f)}、足して戻した回あり {sum(bool(r.get('back')) for r in v)}、手間の上限で止まった {sum(r.get('why') == 'work' for r in v)}")
        for t in (.1, .05, .01): print(f"  ループの伸びの {t:.0%} 以上を足した: {sum(x >= t for x in g.values())} " + ("、".join(f"{p} {x:.0%}" for p, x in sorted(g.items(), key=lambda t: -t[1]) if x >= t) if t == .05 else ""))
        print("  終わりまで行かなかった:", {r["p"]: r["end"] for r in v if r["end"] != "ok"})
if sys.argv[1] == "sum": summ(); sys.exit()
done = {json.loads(l)["p"] for l in open(OUT)} if OUT.exists() else set()
with ThreadPoolExecutor(int(sys.argv[2])) as ex: list(ex.map(one, [p for p in dict.fromkeys(P58 + P240) if p not in done]))

"""LCGSEEN の入・切で、LCG の行の締め (tighten_le_row) と覚え (RowSeen) に使う CPU の割合を比べる。python3 seenshare.py <並列> → seenshare.jsonl。1T・種 1・250 秒、perf 499 Hz (呼び出しの鎖なし、展開された関数は llvm-symbolizer で見る)"""
import collections, glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = Path("/home/user/es_lc"); PERF = sorted(glob.glob("/usr/lib/linux-tools*/perf") + glob.glob("/usr/lib/linux-tools/*/perf"))[-1]
so = next((WT / "python/enomoto_solver").glob("_core*.so")).resolve(); OUT = D / "seenshare.jsonl"
delta = next(int(m[2], 16) - int(m[1], 16) for l in subprocess.run(["readelf", "-lW", str(so)], capture_output=True, text=True).stdout.splitlines() if (m := re.match(r"\s+LOAD\s+(0x\w+)\s+(0x\w+).* R E ", l)))
def one(a):
    p, v = a; data = f"/home/user/perf_w2/ss_{p}_{v}.data"; env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LCGSEEN=v)
    r = subprocess.run([PERF, "record", "-F", "499", "-o", data, "--", sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(D.parents[1] / ".miplib_cache" / f"{p}.mps"), "--time-limit", "250", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    C = collections.Counter()
    for l in subprocess.run([PERF, "script", "-i", data, "-F", "ip,sym,symoff,dso,dsoff"], capture_output=True, text=True).stdout.splitlines():
        m = re.search(r"\(([^()]*?)\+0x([0-9a-f]+)\)$", l.strip()); C[int(m[2], 16) + delta if m and "_core" in m[1] else -1] += 1
    os.remove(data); ads = [a for a in C if a >= 0]
    o = subprocess.run(["llvm-symbolizer", "--obj=" + str(so), "--inlines", "--demangle"], input="\n".join(map(hex, ads)) + "\n", capture_output=True, text=True).stdout.split("\n\n"); H = collections.Counter()
    for a, g in zip(ads, o):
        for k in ("tighten_le_row", "RowSeen", "run_under"):
            if k in g: H[k] += C[a]
        if "tighten_le_row" in g or "RowSeen" in g: H["両方"] += C[a]
    t = sum(C.values()); res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    js = {"problem": p, "seen": v, "cpu": t / 499, "nodes": res["nodes"], **{k: round(100 * x / t, 2) for k, x in H.items()}}; print(js, flush=True); open(OUT, "a").write(json.dumps(js, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(one, [(p, v) for p in ("cost266-UUE", "eilA101-2", "s100") for v in ("1", "0")]))

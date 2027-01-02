"""行の分枝の測り: python measure.py 出力.jsonl 並べる数 秒の上限 スレッド 「種の列」 「腕の列」 [--cut] 問題…
種は 1・2・3 か q1・q2 (列と行の並べ替え)。腕は base か BRROW の値 (`1` など)。同じ問題・種の腕は続けて走らせる (並べる数が 2 以上なら同時に走る)。
既にある結果は飛ばす。走っている間は計測中の印を置く (../treecnt_20270101/common.py と同じ形)"""
import atexit, json, os, re, signal, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; CACHE = R / ".miplib_cache"
V = {p: v["value"] for p, v in json.load(open(R / "analysis/rel240c_20261204/solu.json")).items() if v and v.get("kind") == "opt"}
def maximize(p):
    for l in open(CACHE / f"{p}.mps"):
        t = l.split()
        if t and (t[0].startswith("MAX") or (t[0] == "OBJSENSE" and len(t) > 1 and t[1].startswith("MAX"))): return True
        if t and t[0] == "ROWS": return False
def mark(what):
    M = Path(subprocess.run(["git", "-C", str(R), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
    M.write_text(f"pid {os.getpid()}\nwhat brrow {what}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    def un():
        if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
    atexit.register(un); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
def one(p, seed, arm, tl, th, cut, more={}):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": str(th), "PYTHONPATH": str(R / "python")} | more
    if seed[0] == "q": e |= {"ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_REORDER": "0"}
    else: e["ENOMOTO_T_MIP_SEED"] = seed
    if not arm.startswith("base"): e["ENOMOTO_MIP_BRROW"] = arm.split("@")[0]
    if "@" in arm: e["ENOMOTO_MIP_BRROW_DMAX"] = arm.split("@")[1]  # `1e@6` = 深さ 6 まで
    mps = CACHE / f"{p}.mps"
    if seed[0] == "q": mps = permuted(p, int(seed[1:]))
    if cut:
        o = V[p]; d = 1e-6 * max(1.0, abs(o)); e |= {"ENOMOTO_MIP_CUTOFF": repr(o - d if maximize(p) else o + d), "ENOMOTO_MIP_CUTOFF_USER_TREE": "1"}
    r = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)], env=e, capture_output=True, text=True, errors="replace", cwd="/")
    try: q = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: q = {"status": "crash", "err": r.stderr[-1500:]}
    m = ([None] + list(re.finditer(r"^BRROW: .*$", r.stderr, re.M)))[-1]  # 再スタートのたびに出る。数は通しなので最後の行を使う
    it = ([None] + re.findall(r"lp_iters (\d+) sb_iters (\d+)", r.stderr))[-1]; tk = ([None] + re.findall(r"^MIP: TICKS cpu \S+ (total .*)$", r.stderr, re.M))[-1]  # 一致の確かめ用: 反復と手間の数え
    return {"it": it, "tk": tk, "p": p, "seed": seed, "arm": arm, "th": th, "tl": tl, "cut": cut, "brrow": m and m.group(0)} | {k: q.get(k) for k in ("status", "objective", "bound", "nodes", "time", "warn", "err", "root_bound")}
def permuted(p, k):
    d = CACHE / "perm_p58"; d.mkdir(exist_ok=True); q = d / f"{p}_q{k}.mps"  # ../rootrins_20261229/mk_p58.py と同じ作り方
    if not q.exists(): subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(CACHE / f"{p}.mps"), str(q), str(k)], check=True)
    return q
if __name__ == "__main__":
    cut = "--cut" in sys.argv; a = [x for x in sys.argv[1:] if x != "--cut"]
    out, par, tl, th, seeds, arms, ps = Path(a[0]), int(a[1]), float(a[2]), int(a[3]), a[4].split(","), a[5].split(","), a[6:]
    done = {(r["p"], r["seed"], r["arm"], r["th"], r["tl"], r["cut"]) for r in map(json.loads, open(out))} if out.exists() else set()
    jobs = [(p, s, x) for p in ps for s in seeds for x in (arms if (ps.index(p) + seeds.index(s)) % 2 == 0 else arms[::-1]) if (p, s, x, th, tl, cut) not in done]
    for p, s, _ in jobs:
        if s[0] == "q": permuted(p, int(s[1:]))
    mark(f"{out.name} {th}T")
    def go(j):
        r = one(*j, tl, th, cut)
        with open(out, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(r["p"], r["seed"], r["arm"], r["status"], r["objective"], r["bound"], r["nodes"], r["time"], r["brrow"], flush=True)
    with ThreadPoolExecutor(par) as ex: list(ex.map(go, jobs))

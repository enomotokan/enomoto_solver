"""値をなくす束の道筋の比べ (../remove_cuts.md)
走らせる: python3 path_cmp.py run 結果.jsonl.gz 本数 秒 スレッド 種 問題,問題,...|p58 作業木 札 [環境変数=値 ...]   (同じファイルに札を変えて足す。続きから回る)
比べる:   python3 path_cmp.py cmp 結果.jsonl.gz 基準の札 札 ...
道筋の印 = 根のカットのラウンドの行 (本数・候補・LP の反復・行数・目的値、秒は除く) と、暫定解の (値, ノード) の並び。両方 optimal なら印の並びとノード数・目的値が
全部同じことを、時間切れなら短い側の終わりまで同じこと (時間で切れる所は違ってよい) を見る。秒は並列に走らせるので目安だけ。"""
import atexit, gzip, json, math, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]
def load(f): return [json.loads(l) for l in gzip.open(f, "rt")] if Path(f).exists() else []
if sys.argv[1] == "run":
    out, np_, tl, th, seed, probs, wt, tag = sys.argv[2:10]; extra = dict(a.split("=", 1) for a in sys.argv[10:]); tl = float(tl); wt = Path(wt)
    sys.path.insert(0, str(MAIN / "scripts"))
    import run_miplib_benchmark as rb
    P = list(dict.fromkeys(j[0] for j in json.load(open(D.parent / "jobs_dc2.json")))) if probs == "p58" else [p for p in probs.split(",") if p]
    done = {(r["tag"], r["problem"], r["seed"], r["threads"]) for r in load(out)}; lock = threading.Lock()
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(wt / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_THREADS=th); env.update(extra)
    CR = re.compile(r"^MIP: cut round (\d+): (\d+) cuts \(of (\d+),.*?LP (\d+) iters\), LP rows (\d+).*?obj (\S+)"); IN = re.compile(r"new incumbent (\S+) at node (\d+)")
    def one(p):
        if (tag, p, int(seed), int(th)) in done: return
        t0 = time.time()
        try:
            r = subprocess.run([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", str(tl), "--threads", th], env=env, capture_output=True, text=True, timeout=tl * 2 + 120, cwd="/")
            o, e, rc = r.stdout, r.stderr, r.returncode
        except subprocess.TimeoutExpired as x: o, e, rc = "", (x.stderr or b"").decode(), "timeout"
        res = next((json.loads(l) for l in reversed(o.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": rc})
        sig = [" ".join(("R",) + m.groups()) for l in e.splitlines() if (m := CR.match(l))]; inc = [" ".join(m.groups()) for l in e.splitlines() if (m := IN.search(l))]
        rec = {"tag": tag, "problem": p, "seed": int(seed), "threads": int(th), "tl": tl, "env": extra, "result": res, "sig": sig, "inc": inc, "panic": "panicked" in e, "caphit": sorted({l[7:60] for l in e.splitlines() if l.startswith("CAPHIT")})[:8], "wall": round(time.time() - t0, 1)}
        with lock:
            with gzip.open(out, "at") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with ThreadPoolExecutor(int(np_)) as ex: list(ex.map(one, P))
else:
    R = {(r["tag"], r["problem"], r["seed"], r["threads"]): r for r in load(sys.argv[2])}; b = sys.argv[3]
    pre = lambda x, y: next((i for i, (u, v) in enumerate(zip(x, y)) if u != v), None)
    t = lambda r: min(r["result"].get("time") or r["tl"], r["tl"]) if r["result"]["status"] in ("optimal", "infeasible") else r["tl"]
    for a in sys.argv[4:]:
        same = []; diff = []; bad = []; q = []
        for (g, p, s, th), r in R.items():
            if g != a or (b, p, s, th) not in R: continue
            z = R[b, p, s, th]; opt = r["result"]["status"] == z["result"]["status"] == "optimal"; q.append(((t(r) + 10) / (t(z) + 10), p))
            if r["panic"] or r["result"]["status"] not in ("optimal", "infeasible", "time_limit") or (opt and abs(r["result"]["objective"] - z["result"]["objective"]) > 1e-4 * max(1, abs(z["result"]["objective"]))): bad.append((p, r["result"]["status"], r["result"].get("objective"), z["result"].get("objective")))
            i = pre(r["sig"], z["sig"]); j = pre(r["inc"], z["inc"])
            if i is None and j is None and (not opt or (r["result"]["nodes"] == z["result"]["nodes"] and len(r["sig"]) == len(z["sig"]))): same.append((p, opt))
            else: diff.append((p, "根" if i is not None else "木", z["result"].get("nodes"), r["result"].get("nodes"), z["result"]["status"][:4], r["result"]["status"][:4], round(t(r) / max(t(z), .1), 2)))
        q.sort(); gm = math.exp(sum(math.log(x[0]) for x in q) / max(len(q), 1)) if q else 0
        print(f"== {a}: 同じ {len(same)} (うち最適 {sum(o for _, o in same)})・違う {len(diff)}、秒の比の目安 {gm:.3f}、最小 {[(p, round(x, 2)) for x, p in q[:3]]} 最大 {[(p, round(x, 2)) for x, p in q[-4:]]}"); [print("   違う", *d) for d in diff]
        if bad: print("   !! おかしい", bad)

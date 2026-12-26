"""1T の道が走るたびに同じかの繰り返し: python3 det.py 問題 種 回数 腕 (def・z・off0) [TL] → det.jsonl、割れたときのログは gapnow_vb/zeroside/det/。
3 本並列 (割れた 1 回が run.py の 3 本並列のときだったため)。z は ENOMOTO_MIP_ZEROSIDE=1v (子の経過も出す) で「ZEROSIDE: ended」の行まで、def は最初の解の行まで見て止める (TL は変えない)。
off0 は目的を 0 にした同じ問題を既定で単独に解く (子と同じ仕事を試作なしで)。
h = 秒と時刻を消した全部の行のハッシュ、key = 目印の行 (解・子の終わり)。経過の行 (数秒おき) は出る所が時計で決まるので h には入れず、同じノード数の行だけを同じかどうか比べる。"""
import atexit, gzip, hashlib, json, os, re, signal, subprocess, sys, threading, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
p, SEED, N, ARM = sys.argv[1:5]; TL = sys.argv[5] if len(sys.argv) > 5 else "90"; sys.argv[1:] = ["1"]
D = Path(__file__).resolve().parent; sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); import vbcount as V
WT = V.ROOT.parent / "es_zero"; L = V.FULL / "zeroside/det"; L.mkdir(parents=True, exist_ok=True)
W = '''
import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = bh._read_our_model(Path(sys.argv[1])); r = m.solve(None, False, float(sys.argv[2]), None, None, 1); print(r["status"], r["objective"], r["nodes"], file=sys.stderr)
'''
STOP = {"def": "MIP: new incumbent", "z": "MIP: ZEROSIDE: ended", "off0": "\0"}[ARM]
def zero(f):
    """MPS の目的の行の係数を消した写しを作る (目的の行の名前は最初の N 行)"""
    o = L / f"{p}_zero.mps"; op = gzip.open if str(f).endswith(".gz") else open; obj = sec = None; out = []
    for l in op(f, "rt"):
        w = l.split()
        if l[:1] not in " \t*": sec = w[0] if w else sec
        elif sec == "ROWS" and w[0] == "N" and obj is None: obj = w[1]
        elif sec == "COLUMNS" and obj in w[1::2] and "'MARKER'" not in w:
            q = [(a, b) for a, b in zip(w[1::2], w[2::2]) if a != obj]
            l = f"    {w[0]}  " + "  ".join(f"{a} {b}" for a, b in q) + "\n" if q else f"    {w[0]}  {obj} 0\n"
        out.append(l)
    o.write_text("".join(out)); return o
def one(i):
    env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_MIP_LOG="1", OPENBLAS_NUM_THREADS="1", **({"ENOMOTO_MIP_ZEROSIDE": "1v"} if ARM == "z" else {}))
    t = time.time(); q = subprocess.Popen([sys.executable, "-c", W, str(F), TL], env=env, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, errors="replace", cwd="/"); ls = []
    for l in q.stderr:
        ls.append(l)
        if l.startswith(STOP): q.kill(); break
    q.wait(); nodes = {}; body = []
    for l in ls:
        m = re.search(r"nodes +(\d+) open +(\d+) .*?lp_iters (\d+)", l)
        if m: nodes.setdefault(m[1], [m[2], m[3]]); continue
        body.append(re.sub(r"\d+\.\d+e?-?\d*", "_", l) if re.search(r"\d ?s\b|secs|time|tick", l) else l)
    key = [re.sub(r" ?\(?[\d.]+s\)?", "", x.strip())[:150] for x in ls if re.match(r"MIP: (new incumbent|ZEROSIDE: (child|ended))", x)][-3:] or [ls[-1].strip()[:150]]
    r = dict(problem=p, seed=SEED, arm=ARM, i=i, h=hashlib.md5("".join(body).encode()).hexdigest()[:8], key=key, sec=round(time.time() - t, 1), nl=len(ls))
    gzip.open(L / f"{p}_s{SEED}_{ARM}_{i}.log.gz", "wt").write("".join(ls))
    with LOCK: open(D / "det.jsonl", "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(time.strftime("%H:%M:%S"), *r.values(), flush=True)
    return json.dumps(key, ensure_ascii=False), nodes
LOCK = threading.Lock()
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow zeroside det\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    F, _ = V.fetch(p)
    if ARM == "off0": F = zero(F)
    with ThreadPoolExecutor(3) as ex: R = list(ex.map(one, range(int(N))))
    print("目印の行:", *Counter(k for k, _ in R).most_common(), sep="\n  ")
    A = {}
    for _, n in R:
        for k, v in n.items(): A.setdefault(k, Counter())[tuple(v)] += 1
    print("同じノード数の経過の行: 比べた", sum(sum(c.values()) > 1 for c in A.values()), "食い違い", {k: dict(c) for k, c in A.items() if len(c) > 1})

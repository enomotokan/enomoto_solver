"""目的の下界・解の値を渡した前処理の縮みの数え (前処理だけ)。python3 pre.py <作業木> <res.jsonl> <並列> [問題 …]
腕: a = 何もなし、b = 上限 (解) だけ、c = 下界と上限、l = 下界だけ、d = c の前処理の後で目的の下限だけ外して前処理をもう 1 度、c2 = c の前処理の後を外さずにもう 1 度 (d の対照)、a2 = a をもう 1 度。
目的が 1 列ならその列の境界、そうでなければ行 L <= c x <= U を足す (どちらも相対 1e-6 緩める)。どの腕も highspy で書き直した MPS を使う。
f = 終わりの解を上限にした形 (解が早く出たときの見込み)。腕は環境変数 BP_ARMS で選ぶ (既定は a b c f)。
大きさは ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3 (対称性の行の後) の書き出しから、固定されていない列・それを含む行・非零。成分に分ける道は書き出さないので COMPSPLIT=0。"""
import json, os, re, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import highspy, numpy as np
sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[1]); OUT = Path(sys.argv[2]); NP = int(sys.argv[3]); INP = json.load(open(D / "inputs.json"))["use"]; UE = os.environ.get("BP_U")  # BP_U: 別の L・U の表 (JSON)
if UE: INP = {p: {**INP.get(p, {}), **v} for p, v in json.load(open(UE)).items()}
PS = sys.argv[4:] or sorted(INP, key=lambda p: os.path.getsize(MAIN / f".miplib_cache/{p}.mps") if (MAIN / f".miplib_cache/{p}.mps").exists() else 0)
KEEP = os.environ.get("BP_KEEP"); INF = highspy.kHighsInf; ARMS = os.environ.get("BP_ARMS", "a b c f").split(); LK = threading.Lock(); done = {(r["p"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_COMPSPLIT="0", ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")


def read(f):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); return h


def size(f):
    h = read(f); lp = h.getLp(); A = lp.a_matrix_; m, n = lp.num_row_, lp.num_col_; st, ix = np.array(A.start_), np.array(A.index_)
    free = np.array(lp.col_lower_) < np.array(lp.col_upper_)
    r, c = (ix, np.repeat(np.arange(n), np.diff(st))) if A.format_ == highspy.MatrixFormat.kColwise else (np.repeat(np.arange(m), np.diff(st)), ix)
    k = free[c]; return dict(rows=int(len(np.unique(r[k]))), cols=int(free.sum()), nz=int(k.sum()), cost_cols=int((np.array(lp.col_cost_) != 0)[free].sum()))


def bound(src, dst, lo, up):
    """目的を [lo, up] に入れる (None は入れない)。元の向きの目的値"""
    h = read(src); lp = h.getLp(); c = np.array(lp.col_cost_); J = np.nonzero(c)[0]; e = lambda v: 1e-6 * max(1.0, abs(v))
    mx = lp.sense_ == highspy.ObjSense.kMaximize; L, U = lo, up
    if mx: L, U = up, lo  # 最大化なら解が下、下界 (双対側) が上
    a = -INF if L is None else L - e(L) - lp.offset_; b = INF if U is None else U + e(U) - lp.offset_
    if L is not None or U is not None:
        if len(J) == 1:
            j = int(J[0]); k = c[j]; x, y = (a / k, b / k) if k > 0 else (b / k, a / k); h.changeColBounds(j, max(x, lp.col_lower_[j]), min(y, lp.col_upper_[j]))
        else: h.addRow(a, b, len(J), J.astype(np.int32), c[J])
    h.writeModel(str(dst)); return len(J)


def droplo(src, dst, col0):
    """前処理の後 (最小化) の問題から目的の下限を外す: 目的に平行な行の下側。目的が 1 列なら、その列の下限を a の前処理の後の値 (なければ元の値) に戻す"""
    h = read(src); lp = h.getLp(); c = np.array(lp.col_cost_); fr = np.array(lp.col_lower_) < np.array(lp.col_upper_); J = np.nonzero(c * fr)[0]; n = 0
    if len(J) == 1 and col0 is not None:
        j = int(J[0]); h.changeColBounds(j, col0, lp.col_upper_[j]); n = 1
    elif len(J):
        A = h.getLp().a_matrix_; m = lp.num_row_; r0, cnt = {}, None
        for i in range(m):
            _, a, b, k = h.getRow(i)[:4]
            if k < len(J) or a <= -INF: 
                if k < len(J) or b >= INF: continue
            _, ix, v = h.getRowEntries(i); q = {int(x): y for x, y in zip(ix, v) if fr[x]}
            if len(q) != len(J) or any(int(x) not in q for x in J): continue
            t = q[int(J[0])] / c[J[0]]
            if all(abs(q[int(x)] - t * c[x]) <= 1e-7 * abs(t * c[x]) for x in J):
                if t > 0 and a > -INF: h.changeRowBounds(i, -INF, b); n += 1
                if t < 0 and b < INF: h.changeRowBounds(i, a, INF); n += 1
    h.writeModel(str(dst)); return n, len(J)


def run(f, dump, tl=600):
    t0 = time.time(); e = dict(env0, ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(dump)); q = subprocess
    try: r = q.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "3600", "--threads", "1"], env=e, cwd="/", capture_output=True, text=True, timeout=tl)
    except q.TimeoutExpired: return dict(st="時間切れ", wall=round(time.time() - t0, 2))
    m = re.search(r"presolve finished in ([\d.]+)s \(before", r.stderr); js = [l for l in r.stdout.splitlines() if l.startswith("{")]; o = dict(wall=round(time.time() - t0, 2), sec=float(m[1]) if m else None)
    if dump.exists(): return dict(o, st="ok", **size(dump))
    if js: v = json.loads(js[-1]); return dict(o, st="前処理で終わる:" + v["status"], obj=v.get("objective"))
    return dict(o, st="失敗", rc=r.returncode, err=r.stderr[-300:])


def go(p):
    if all((p, a) in done for a in ARMS): return
    v = INP[p]
    with tempfile.TemporaryDirectory(dir=os.environ.get("BP_TMP")) as T:
        T = Path(T); S = {}
        with LK: src = rb.fetch(p, MAIN / ".miplib_cache")
        def put(a, r):
            with LK, open(OUT, "a") as f: f.write(json.dumps(dict(p=p, arm=a, **r), ensure_ascii=False) + "\n")
            print(time.strftime("%H:%M:%S"), p, a, r.get("st"), r.get("rows"), r.get("cols"), r.get("nz"), r.get("sec"), flush=True)
        B = dict(a=(None, None), b=(None, v["U"]), l=(v["L"], None), c=(v["L"], v["U"]), f=(None, v.get("F", v["U"])))
        for a in ARMS:
            if a not in B or (p, a) in done or (a == "f" and v.get("F", v["U"]) == v["U"]): continue
            lo, up = B[a]
            k = bound(src, T / f"{a}.mps", lo, up); r = run(T / f"{a}.mps", T / f"{a}.p.mps"); S[a] = r; put(a, dict(r, ncost=k))
        def again(x, a, prep=None):
            if S[x]["st"] != "ok": return
            y = T / f"{a}.mps"; kw = {}
            if prep: kw["dropped"], kw["cost_left"] = prep(T / f"{x}.p.mps", y)
            else: read(T / f"{x}.p.mps").writeModel(str(y))
            put(a, dict(run(y, T / f"{a}.p.mps"), **kw))
        if not set(ARMS) & {"d", "a2", "c2"}: return
        lo0 = None
        if S["a"]["st"] == "ok" and S["c"]["st"] == "ok":
            A = read(T / "a.p.mps").getLp(); c = np.array(A.col_cost_); J = np.nonzero(c)[0]; lo0 = A.col_lower_[int(J[0])] if len(J) == 1 else -INF
        again("a", "a2"); again("c", "c2"); again("c", "d", lambda x, y: droplo(x, y, lo0))
        if KEEP: subprocess.run(["cp", *map(str, (T / f"{a}.mps" for a in "abcd" if (T / f"{a}.mps").exists())), KEEP + "/"]) if len(PS) == 1 else [subprocess.run(["cp", str(T / f"{a}.mps"), f"{KEEP}/{p}.{a}.mps"]) for a in "abcd" if (T / f"{a}.mps").exists()]


with ThreadPoolExecutor(NP) as ex:
    for f in [ex.submit(go, p) for p in PS]:
        try: f.result()
        except Exception as e: print("ERR", repr(e)[:300], flush=True)

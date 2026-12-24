"""消す側の 3 つ (LIFTSPP_ROWLEN・PRR_MIN_ROW_FRAC・DOMCOL_REPRESOLVE_FRAC) をなくした形と既定の道筋が、P58 の外の難しい 20 問で同じか
(removeA_20261224/hard.py の写し。同じ版で環境変数だけを替える)。python3 hard_pre.py - - <ログを置く所> [上限の秒] [スレッド数] [問題...]
なくした形は環境変数 EXTRA (空白区切り)、既定は「liftrow・domrep の印と PRR_MIN_ROW_FRAC=1e-12」。1e-12 は消した形と同じ
(0 にすると、かけ直しで問題が小さくならなかったときに捨てる判定ごと消えるので使わない)。比べ方は元の台本と同じ。"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
A, B, DIR = sys.argv[1], sys.argv[2], Path(sys.argv[3]); TL = sys.argv[4] if len(sys.argv) > 4 else "300"; TH = sys.argv[5] if len(sys.argv) > 5 else "1"
import re
SEC = re.compile(r"(?:expected |time left )Some\([^)]*\)|secs \d+(?:\.\d+)?|\d+(?:\.\d+)?(?:e-?\d+)? ?(?:ms|us|µs|s|秒)\b")
LOGS = "--logs" in sys.argv; DIR.mkdir(parents=True, exist_ok=True)
S = re.compile(r"MIP:.*?nodes\s+(\d+) open\s+(\d+) lb (\S+) ub (\S+) lp_iters (\d+) sb_iters (\d+) sb_lps (\d+).*?node_iters (\d+).*?heur_iters (\d+) dive_iters (\d+)")
def prog(err):
    # 鍵は (何本目の木か, ノード数)。再スタートの後やサブ MIP の木のノード数と取り違えない
    d, k = {}, 0
    for l in err.splitlines():
        if "tree start" in l: k += 1
        elif m := S.search(l): d.setdefault((k, int(m[1])), m.groups()[1:])
    return d
P = [a for a in sys.argv[6:] if a != "--logs"] or "ex10 ex9 dano3_5 germanrr cmflsp50-24-8-8 neos-957323 irp csched007 bnatt400 net12 fastxgemm-n2r6s0t2 swath3 physiciansched3-3 supportcase33 cod105 rococoC10-001000 mzzv11 lotsize chromaticindex512-7 sct2".split()
sys.path.insert(0, (A if A != "-" else str(Path(__file__).resolve().parents[2])) + "/scripts")
import run_miplib_benchmark as rb  # noqa: E402
EXTRA = os.environ.get("EXTRA", "ENOMOTO_MIP_NOCONST=liftrow,domrep ENOMOTO_T_MIP_PRR_MIN_ROW_FRAC=1e-12")
ROOT = str(Path(__file__).resolve().parents[2])
def one(on, mps):
    wt = ROOT
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=wt + "/python", ENOMOTO_MIP_THREADS=TH, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    if on: env.update(kv.split("=", 1) for kv in EXTRA.split())
    r = subprocess.run([sys.executable, wt + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", TL, "--threads", TH], env=env, cwd="/", capture_output=True, text=True)
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]
    return (json.loads(js[-1]) if js else {"status": f"crash {r.returncode}"}), [SEC.sub("#", l) for l in r.stderr.splitlines() if "tick" in l], r.stderr
def go(p):
    if LOGS:
        r = []
        for t in "ab":
            e = (DIR / f"{p}_{TH}_{t}.log").read_text(); r.append((json.loads(e.splitlines()[0]) if e.startswith("{") else {}, [SEC.sub("#", l) for l in e.splitlines() if "tick" in l], e))
        return p, r
    mps = rb.fetch(p, Path(ROOT) / ".miplib_cache"); r = [one(w, mps) for w in (False, True)]
    for t, x in zip("ab", r): (DIR / f"{p}_{TH}_{t}.log").write_text(json.dumps(x[0]) + "\n" + x[2])
    return p, r
bad = 0
with ThreadPoolExecutor(4 if TH == "1" else 1) as ex:
    for p, ((x, t, e), (y, u, f)) in ex.map(go, P):
        s = f"{x.get('status')}/{y.get('status')} ノード {x.get('nodes')}/{y.get('nodes')} 目的値 {x.get('objective')}/{y.get('objective')} 秒 {x.get('time', 0):.1f}/{y.get('time', 0):.1f}"
        if TH != "1": print(p, s, flush=True); continue
        done = x.get("status") == y.get("status") == "optimal"
        if done: ok = t == u and all(x.get(k) == y.get(k) for k in ("nodes", "objective", "bound")); n = len(t)
        else:
            g, h = prog(e), prog(f); c = sorted(set(g) & set(h)); q = [i for i in c if g[i] != h[i]]; ok = bool(c) and not q
            print("同じ" if ok else "違う", p, s, f"ノード数が同じ行 {len(c)} (最大 {c[-1] if c else None}) のうち違う {len(q)}", *(f"\n  {i} {g[i]} {h[i]}" for i in q[:2]), flush=True)
            bad += not ok; continue
        bad += not ok
        w = "" if ok else next((f"\n  {i} - {a[:260]}\n  {i} + {b[:260]}" for i, (a, b) in enumerate(zip(t, u)) if a != b), " 行数だけ違う")
        print("同じ" if ok else "違う", p, s, f"比べた tick の行 {n}", w, flush=True)
print(f"{len(P)} 問中 違う {bad}")

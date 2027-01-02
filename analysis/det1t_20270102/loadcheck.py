"""1T の既定が混んだ台でも決定的かの確かめ: 同じ問題・同じ種を何本も同時に走らせ、状態・値・下界・節・LP の反復・LP ごとの書き出しが全部同じかを見る。

  PYTHONPATH=<版の python> python3 loadcheck.py [--copies 6] [--par 12] [--nodes 200] [--tl 300] [--seed 1] [--keep 置き場] [--env 名前=値 ...] 問題…

- 混ませ方: --par を台のコアの数より多くする (既定はコアの数の 3 倍)。問題の順に 1 本ずつ混ぜて並べるので、同じ問題の本どうしは違う混み方に当たる。
- 道筋が秒の上限で切れると必ず割れる。時間の上限 (--tl) に着いた本は「時間切れ」と数え、割れとは分ける (節を減らすか --tl を延ばす)。
- LP ごとの書き出しは ENOMOTO_T_DETLOG (src/simplex/mip_lp.rs の detlog)。割れたら、スレッドごとに初めて違う行を出す。
- 終わりの行「割れ N」が 0 なら一致。終了コードも割れの数 (0 か 1)。問題は <リポジトリ>/.miplib_cache/<名前>.mps
"""
import argparse, collections, glob, json, os, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; KEYS = ("status", "objective", "best_bound", "nodes", "lp_iterations")
if sys.argv[1:2] == ["--w"]:
    sys.path.insert(0, str(R / "scripts"))
    from enomoto_solver import benchmark_highs as bh
    m = bh._read_our_model(Path(sys.argv[2]))[0]; t = time.perf_counter(); r = m.solve(None, False, float(sys.argv[3]), 1e-4, None, 1)
    print("@@" + json.dumps([[repr(r.get(k)) for k in KEYS], time.perf_counter() - t])); sys.stdout.flush(); os._exit(0)
a = argparse.ArgumentParser(); a.add_argument("ps", nargs="+"); a.add_argument("--copies", type=int, default=6); a.add_argument("--par", type=int, default=3 * os.cpu_count())
a.add_argument("--nodes", type=int, default=200); a.add_argument("--tl", type=float, default=300); a.add_argument("--seed", default="1"); a.add_argument("--keep"); a.add_argument("--env", nargs="*", default=[])
a = a.parse_args(); D = Path(a.keep or tempfile.mkdtemp(prefix="loadcheck_")); D.mkdir(parents=True, exist_ok=True)
def run(j):
    p, k = j; log = D / f"{p}.{k}"
    for f in glob.glob(f"{log}.*"): os.unlink(f)
    e = {x: v for x, v in os.environ.items() if not x.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": a.seed, "ENOMOTO_MIP_NODE_LIMIT": str(a.nodes), "ENOMOTO_T_DETLOG": str(log)} | dict(x.split("=", 1) for x in a.env)
    q = subprocess.run([sys.executable, __file__, "--w", str(R / ".miplib_cache" / f"{p}.mps"), str(a.tl)], env=e, capture_output=True, text=True, errors="replace")
    o = [l[2:] for l in q.stdout.splitlines() if l.startswith("@@")]
    return json.loads(o[0]) if o else [["異常", q.stderr[-400:]], 0.0]
J = [(p, k) for k in range(a.copies) for p in a.ps]
left = collections.Counter(p for p, _ in J); res = collections.defaultdict(dict); bad = late = 0
def parts(p, k): return {f[len(f"{D / p}.{k}."):]: f for f in glob.glob(f"{glob.escape(str(D / p))}.{k}.*")}
def report(p):
    global bad, late
    R_ = res[p]; v = [R_[k][0] for k in range(a.copies)]; s = [round(R_[k][1], 1) for k in range(a.copies)]
    if any("time" in str(x[0]).lower() for x in v): late += 1; print(f"時間切れ {p} 秒 {s}", *map(str, v), sep="\n   ", flush=True); return
    F = [parts(p, k) for k in range(a.copies)]; why = []
    for t in sorted(set().union(*F)):
        if any(t not in f for f in F): why.append(f"スレッド {t} の書き出しがある本とない本"); continue
        L = [open(f[t]).read().splitlines() for f in F]
        if all(l == L[0] for l in L): continue
        i = next(i for i in range(max(map(len, L))) if len({l[i] if i < len(l) else None for l in L}) > 1)
        why.append(f"スレッド {t} の {i + 1} 行目 (全 {[len(l) for l in L]} 行) で初めて違う:"); why += [f"   本 {k}: {l[i] if i < len(l) else '(終わり)'}" for k, l in enumerate(L)]
    split = len({json.dumps(x) for x in v}) > 1 or bool(why) or v[0][0] == "異常"; bad += split
    print(f"{'割れ' if split else '一致'} {p} 節 {v[0][3] if len(v[0]) > 3 else '?'} 反復 {sorted({x[4] for x in v if len(x) > 4})} 秒 {s}", *why, *([] if len({json.dumps(x) for x in v}) == 1 and v[0][0] != "異常" else map(str, v)), sep="\n   ", flush=True)
    if not split and not a.keep:
        for f in F: [os.unlink(x) for x in f.values()]
with ThreadPoolExecutor(a.par) as ex:
    from concurrent.futures import as_completed
    fu = {ex.submit(run, j): j for j in J}
    for f in as_completed(fu):
        p, k = fu[f]; res[p][k] = f.result(); left[p] -= 1
        if not left[p]: report(p)
print(f"{len(a.ps)} 問 × {a.copies} 本 ({a.par} 本同時、{os.cpu_count()} コア): 割れ {bad}、時間切れ {late}" + (f"。書き出し {D}" if bad or a.keep else ""))
if not bad and not a.keep: shutil.rmtree(D)
sys.exit(min(bad, 1))

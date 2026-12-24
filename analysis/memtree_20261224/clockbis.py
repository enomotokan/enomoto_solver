"""時計の読み手の二分探索と総当たり。python3 clockbis.py <版> <問題> <読み手の記録 (CLOCKSITE_OUT)> <倍率 0.3> [秒 200]
読み手を「記録の番地の列の一番内側の自前の行」で分け、全部をずらした走で道筋 (ノード・LP 反復・ticks) が変わるなら、半分ずつにして変える行を絞る。
一律にずらすと「時間どうしの比」を見る判定は変わらないので、環境変数 EACH=1 なら 1 行ずつ単独でずらし、変わった行と ticks を全部出す。"""
import collections, glob, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
WT = Path(__file__).resolve().parents[2]; A, P, REC, MUL = sys.argv[1:5]; TL = sys.argv[5] if len(sys.argv) > 5 else "200"
SO = next(Path(f"/home/user/es_ab/{A}/python/enomoto_solver").glob("_core*.so"))
sym = shutil.which("llvm-symbolizer") or sorted(glob.glob("/usr/lib/llvm-*/bin/llvm-symbolizer"))[-1]
R = [l.split() for l in open(REC)]; adr = sorted({a for r in R for a in r[1:] if a != "0"})
o = subprocess.run([sym, "--obj=" + str(SO), "--inlines", "--relativenames"], input="\n".join("0x" + a for a in adr) + "\n", capture_output=True, text=True).stdout
loc = {}
for a, b in zip(adr, o.split("\n\n")):
    fr = [(m[1], fn.split("::")[-1][:40]) for fn, ln in zip(b.strip().splitlines()[::2], b.strip().splitlines()[1::2]) if (m := re.search(r"(src/[\w/]+\.rs:\d+)", ln)) and not re.search(r"rustc|registry|library/", ln)]
    loc[a] = fr
site = collections.defaultdict(set); cnt = collections.Counter()
for r in R:
    for a in r[1:]:
        if loc.get(a): site[loc[a][0]].add(a); cnt[loc[a][0]] += int(r[0]); break
S = sorted(site); print("読み手の行", len(S), flush=True)
def run(ss):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(LD_PRELOAD="/home/user/es_ab/clocksite.so", CLOCKSITE_MUL=MUL, CLOCKSITE_PICK=",".join(sorted(a for s in ss for a in site[s])), PYTHONPATH=str(SO.parents[1]), OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
    pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{P}.mps"), "--time-limit", TL, "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    tk = re.findall(r"MIP: TICKS cpu.*?total (\d+)", pr.stderr); it = re.findall(r"nodes (\d+).*?lp_iters (\d+)", pr.stderr); return (tk[-1:] or [None])[0], (it[-1:] or [None])[0]
with ThreadPoolExecutor(3) as ex: b = list(ex.map(run, [[], [], S]))
print("元", b[0], b[1], "全部ずらす", b[2], flush=True); base = {b[0], b[1]}
if os.environ.get("EACH"):
    with ThreadPoolExecutor(4) as ex:
        for s, r in zip(S, ex.map(lambda s: run([s]), S)):
            if r not in base: print("**", s, "回数", cnt[s], r, flush=True)
    print("済み"); sys.exit()
def go(ss, d=0):
    if len(ss) == 1: print("** 変える行", ss[0], "回数", cnt[ss[0]], flush=True); return
    h = [ss[: len(ss) // 2], ss[len(ss) // 2:]]
    with ThreadPoolExecutor(2) as ex: r = list(ex.map(run, h))
    print("  " * d, [(len(x), y) for x, y in zip(h, r)], flush=True)
    for x, y in zip(h, r):
        if y not in base: go(x, d + 1)
    if all(y in base for y in r): print("  " * d, "組でだけ変わる", ss[:12], flush=True)
if b[2] not in base: go(S)

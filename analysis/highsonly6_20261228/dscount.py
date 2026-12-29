# DUALSTACK=1 の固定の数え: 240 問の根だけ (1T・種 1・ノード 1 まで・上限 300 秒) を DUALSTACK=1 で 1 走ずつ流し、段の前後の「新しく固定した整数列」を抜く。
# 段の前の数 = 頂点の双対と内点の双対でもう固定できた数なので、足し前は 1 走で読める。使い方: python3 dscount.py 作業木 [--mins=110] / python3 dscount.py sum  (続きから回る)
# 1 行: p, status, time, root (外側の根の終わりの秒), used [[空きの整数列, 段の前, 段の後, g の候補, g が見た数, g の固定, g の秒, a の LP, a の固定, a の秒, 段の秒], …], skip (使わなかった回数), chk [[固定, 整数列], …], rst
import gzip, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).parent; M = D.parent.parent; O = D / "dscount.jsonl"; LD = D / "logs_dscount"
N = json.load(open(D.parent / "rel240g_20261228/problems.json"))["all"]
U = re.compile(r"MIP: DUALSTACK: LP .*free integer columns (\d+), .*?degenerate: (\d+) of (\d+) columns, fixed (\d+), (\S+)s \| aimed: (\d+) LPs \d+ iters, fixed (\d+), (\S+)s.*newly fixed (\d+) -> (\d+) \((\S+)s\)")
def parse(x):
    u = [[int(a[0]), int(a[8]), int(a[9]), int(a[2]), int(a[1]), int(a[3]), float(a[4]), int(a[5]), int(a[6]), float(a[7]), float(a[10])] for a in U.findall(x)]
    m = re.search(r"TRSTAT: tree start outer (\S+)", x)
    return dict(root=float(m[1]) if m else None, used=u, skip=len(re.findall(r"DUALSTACK: (?:not used|the vertex)", x)), chk=[[int(a), int(b)] for a, b in re.findall(r"restart check: newly fixed (\d+), integer columns \d+, free at the root (\d+)", x)], rst=len(re.findall(r"^MIP: restart \d+ \(", x, re.M)))
if sys.argv[1] == "sum":
    R = [json.loads(l) for l in open(O)]; ok = [r for r in R if r["used"]]
    B = [(r, [u[2] - u[1] for u in r["used"]]) for r in ok]
    print(f"{len(R)} 問、段が動いた {len(ok)} 問、段の前か後に固定がある {sum(any(u[2] for u in r['used']) for r in ok)} 問、1 本でも足した {sum(sum(d) > 0 for _, d in B)} 問")
    for th in (.01, .05, .1, .2): print(f"  1 回で空きの整数列の {th:.0%} 以上を足した: {sum(any(d >= th * max(u[0], 1) and d for u, d in zip(r['used'], ds)) for r, ds in B)} 問")
    print(f"段の秒: 合計 {sum(u[10] for r in ok for u in r['used']):.1f} (g {sum(u[6] for r in ok for u in r['used']):.1f}、a {sum(u[9] for r in ok for u in r['used']):.1f}) / 根の秒の合計 {sum(r['root'] or r.get('time') or 0 for r in ok):.0f}")
    print("段の秒が根の 5% を超える:", [(r["p"], round(sum(u[10] for u in r["used"]), 1), round(r["root"], 1)) for r in ok if r["root"] and sum(u[10] for u in r["used"]) > .05 * r["root"]])
    for r, ds in sorted(B, key=lambda x: -max(d / max(u[0], 1) for u, d in zip(x[0]["used"], x[1]))):
        i = max(range(len(ds)), key=lambda i: ds[i] / max(r["used"][i][0], 1)); u = r["used"][i]
        if ds[i] >= .01 * u[0]: print(f"{r['p'][:28]:28} 空き {u[0]:7} 固定 {u[1]:7} -> {u[2]:7} (+{ds[i] / max(u[0], 1):.1%})  g {u[5]:6} 本/{u[4]}/{u[3]} {u[6]:.3f}s  a {u[8]:5} 本 {u[9]:.3f}s  段 {len(ds)} 回  根 {r['root']}  再 {r['rst']} {r['status']}")
    sys.exit()
W = Path(sys.argv[1]).resolve(); SRC = (W / "SRC").read_text().strip(); T0 = time.time(); mins = next((float(a[7:]) for a in sys.argv if a.startswith("--mins=")), 110)
sys.path.insert(0, str(M / "scripts")); from check_flags import check
if bad := check(SRC, {"ENOMOTO_MIP_DUALSTACK"})[0]: sys.exit(f"### この版にない札: {bad}")
done = {json.loads(l)["p"] for l in open(O)} if O.exists() else set(); LD.mkdir(exist_ok=True)
def go(p):
    if p in done or time.time() - T0 > mins * 60: return
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_COEF_TIGHTEN_EXACT="2", PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_DUALSTACK="1")
    x = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(M / f".miplib_cache/{p}.mps"), "300", "1", "1e-4"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    keep = [l for l in x.stderr.splitlines() if re.search(r"DUALSTACK|RR2COST|ROOTRESTART2|restart|TRSTAT|solve_mip ends|dual degeneracy", l)]
    with gzip.open(LD / f"{p}.log.gz", "wt") as f: f.write(x.stdout + "\n" + "\n".join(keep))
    L = [l[l.index("{"):] for l in x.stdout.splitlines() if l.startswith(("RES {", "{"))]; r = json.loads(L[-1]) if L else dict(status="crash", rc=x.returncode)
    r = dict(p=p, status=r["status"], rc=r.get("rc"), time=r.get("time"), **parse(x.stderr), src=SRC, at=time.strftime("%m-%d %H:%M"))
    open(O, "a").write(json.dumps(r) + "\n"); print(p, r["status"], round(r["time"] or -1, 1), [u[:3] for u in r["used"]], "使わず", r["skip"], flush=True)
mk = M / ".git/measuring"; mk.write_text(f"pid {os.getpid()}\nwhat dscount\n")
try:
    with ThreadPoolExecutor(3) as ex: list(ex.map(go, N))
finally: mk.unlink(missing_ok=True)
print(len(N), "問 ###", "区切り" if time.time() - T0 > mins * 60 else "済み")

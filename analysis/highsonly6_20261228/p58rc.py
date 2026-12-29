# 試作 ENOMOTO_MIP_RR2COST=r の切・入を P58 で比べる。使い方: python3 p58rc.py 作業木 T [--mins=95] [--q=0] [--only=問題,… --seeds=n [--arms=on,ra,ru,off] (判定によらず種 1〜n の切・入を順を替えて流す)]  (続きから回る、版ごとに別。q1・q2 は並べ替え (permute_mps.py) + REORDER=0)
# 1T は道筋が決まるので「入」を先に流し、判定が替わった (flip) 問題だけ「切」も流す。4T は flip した問題だけ切・入の順を替えて 2 組 (種 1・2)
import gzip, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).parent; M = D.parent.parent; O = D / "p58rc.jsonl"; W = Path(sys.argv[1]).resolve(); T = int(sys.argv[2])
mins = next((float(a[7:]) for a in sys.argv if a.startswith("--mins=")), 95); T0 = time.time(); LIM = 300
Q = next((int(a[4:]) for a in sys.argv if a.startswith("--q=")), 0); TMP = Path("/tmp/claude-0/s/453630643649/scratchpad/perm58"); TMP.mkdir(exist_ok=True)
P = sorted({m[1] for f in (D.parent / "acfix_20261226/logs_p58t").glob("pp_def_t1_*_s1_ours.log.gz") if (m := re.match(r"pp_def_t1_(.*?)(?:_q\d)?_s1_ours", f.name))})
SRC = (W / "SRC").read_text().strip()
sys.path.insert(0, str(M / "scripts")); from check_flags import check
if bad := check(SRC, {"ENOMOTO_MIP_RR2COST"})[0]: sys.exit(f"### この版にない札: {bad}")
R = {(r["p"], r["t"], r["s"], r["who"]): r for r in map(json.loads, open(O)) if r.get("q", 0) == Q and r["src"] == SRC} if O.exists() else {}
def flips(log):  # 判定が、札なしの式と違った回数 (増えた, 減った)
    up = dn = 0; dec = None
    for l in log.splitlines():
        if "ROOTRESTART2 " in l and (m := re.search(r"-> restart (\w+)", l)): dec = m[1]
        elif l.startswith("MIP: RR2COST") and (m := re.search(r"without it: (\w+)", l)): up += dec == "true" and m[1] == "false"; dn += dec == "false" and m[1] == "true"
    return up, dn
def run(p, s, who):
    if (p, T, s, who) in R: return R[p, T, s, who]
    if time.time() - T0 > mins * 60: return None
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_COEF_TIGHTEN_EXACT="2", PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1")
    if who != "off": env["ENOMOTO_MIP_RR2COST"] = "r" if who == "on" else who
    mps = src = M / f".miplib_cache/{p}.mps"
    if Q:
        env["ENOMOTO_MIP_REORDER"] = "0"; mps = TMP / f"{p}__q{Q}.mps"
        if not mps.exists(): subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(src), str(mps), str(Q)], check=True)
    x = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(mps), str(LIM), str(T), "1e-4"], cwd="/", env=env, capture_output=True, text=True)
    (D / "logs_p58rc").mkdir(exist_ok=True)
    with gzip.open(D / f"logs_p58rc/{SRC[:6]}_{p}{f'_q{Q}' if Q else ''}_t{T}_s{s}_{who}.log.gz", "wt") as f: f.write(x.stdout + "\n" + x.stderr)
    L = [l[l.index("{"):] for l in x.stdout.splitlines() if l.startswith(("RES {", "{"))]; r = json.loads(L[-1]) if L else dict(status="crash", rc=x.returncode)
    r = dict(p=p, q=Q, t=T, s=s, who=who, **r, flip=flips(x.stderr), nrst=len(re.findall(r"^MIP: restart \d+ \(", x.stderr, re.M)), src=SRC, at=time.strftime("%m-%d %H:%M"))
    R[p, T, s, who] = r; open(O, "a").write(json.dumps(r) + "\n"); print(p, T, s, who, r["status"], r.get("nodes"), round(r.get("time", -1), 2), "flip", r["flip"], flush=True); return r
ONLY = next((a[7:].split(',') for a in sys.argv if a.startswith('--only=')), None); ARMS = next((a[7:].split(',') for a in sys.argv if a.startswith('--arms=')), ['on', 'off']); NS = next((int(a[8:]) for a in sys.argv if a.startswith('--seeds=')), 2)
def pair(p):
    if ONLY:
        for s in range(1, NS + 1):
            for w in (ARMS if s % 2 else ARMS[::-1]): run(p, s, w)
        return
    a = run(p, 1, "on")
    if not a or not any(a["flip"]): return
    run(p, 1, "off")
    if T > 1: run(p, 2, "off"); run(p, 2, "on")
mk = M / ".git/measuring"; mk.write_text(f"pid {os.getpid()}\nwhat p58rc\n")
try:
    with ThreadPoolExecutor(3 if T == 1 else 1) as ex: list(ex.map(pair, ONLY or P))
finally: mk.unlink(missing_ok=True)
print(len(P), "問 ###", "区切り" if time.time() - T0 > mins * 60 else "済み")

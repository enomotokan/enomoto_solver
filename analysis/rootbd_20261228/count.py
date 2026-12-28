"""根の LP の途中で、双対からの下界が打ち切り値にいつ届くかを数える (診断 ENOMOTO_MIP_ROOTLP_BDSTOP=log): python3 count.py run スレッド 上限秒 並列 [問題...] / sum [上限秒の下限]
240 問 (rel240g) と P58。比べる秒ではなく LP の中の割合を見るので並列で回す。結果 count.jsonl (求解ごとの行をまとめて持つ)、ログは /home/user/losers_full/rootbd/。STOP=1 なら主の根の最初の LP の後で止める (status は crash になる)。版は作業木 /home/user/es_cut。"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]; W = Path("/home/user/es_cut"); OUT = D / "count.jsonl"; F = Path("/home/user/losers_full/rootbd"); F.mkdir(parents=True, exist_ok=True)
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
P58 = [x if isinstance(x, str) else x[0] for x in json.load(open(ROOT / "analysis/ticksec_20261225/p58.json"))]; P240 = json.load(open(ROOT / "analysis/rel240g_20261228/problems.json"))["all"]
if sys.argv[1] == "sum":
    for th in sorted({r["th"] for r in R}):
        L = {}
        for r in R:
            if r["th"] == th: L[r["p"]] = r  # 後の (上限の長い) 走を採る
        print(f"## {th}T: {len(L)} 問")
        for nm, S in (("240 問", P240), ("P58", P58)):
            Q = [L[p] for p in S if p in L]; m = [(r, [x for x in r["lps"] if not x["submip"]]) for r in Q]; first = [(r, x[0]) for r, x in m if x]
            print(f"{nm}: 走 {len(Q)}、根の LP に着いた {len(first)}、始める時に打ち切り値あり {sum(x['can'] for _, x in first)}、2 秒以上 {sum(x['secs'] >= 2 for _, x in first)}、両方 {sum(x['can'] and x['secs'] >= 2 for _, x in first)}")
        for r in L.values():
            for x in r["lps"]:
                if x["can"] and x["secs"] >= 0.5 and not x["submip"] and (x["hit"] is not None or x["secs"] >= 2): print(f"  {r['p']} 再スタート {x['restarts']} {x['st']} {x['secs']:.2f} 秒 LP 値 {x['obj']} 打ち切り値 {x['lim']} 届いた {x['hit']}")
            s = [x for x in r["lps"] if x["submip"]]; sv = sum(x["secs"] - x["hit"] for x in s if x["hit"] is not None); tot = sum(x["secs"] for x in s)
            if sv > 0.5: print(f"  {r['p']} サブ MIP の根の LP {len(s)} 個 {tot:.1f} 秒、うち届いた後 {sv:.1f} 秒 ({sum(x['hit'] is not None for x in s)} 個)")
    sys.exit()
sys.path.insert(0, str(ROOT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
th, tl, par = int(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]); P = sys.argv[5:] or sorted(set(P240) | set(P58)); done = {(r["p"], r["th"], r["tl"]) for r in R}
def one(p):
    if (p, th, tl) in done: return
    try: s = rb.fetch(p, ROOT / ".miplib_cache")
    except Exception as e: print("取れない", p, e); return  # noqa: BLE001
    e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_THREADS=str(th), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_ROOTLP_BDSTOP="log")
    f = F / f"{p}_t{th}_tl{tl:g}.log"
    with open(f, "w") as o:
        q = subprocess.Popen([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(s), "--time-limit", str(tl), "--threads", str(th)], env=e, cwd="/", stderr=o, stdout=o); t0 = time.time()
        # STOP=1: 主の根の最初の LP が終わったら止める (再スタートの根・サブ MIP は数えない)
        while q.poll() is None and time.time() - t0 < 2 * tl + 200:
            time.sleep(0.5)
            if os.environ.get("STOP") and re.search(r"ROOTBD end id=\d+ submip=false", f.read_text(errors="replace")): break
        if q.poll() is None: q.kill()
        q.wait()
    H, L, js = {}, [], {}
    for l in open(f, errors="replace"):
        if l.startswith("{") and '"status"' in l: js = json.loads(l)
        if m := re.search(r"ROOTBD hit id=(\d+) t=(\S+) iter=(\d+) phase=(\w+)", l): H.setdefault(m[1], (float(m[2]), int(m[3]), m[4]))
        if m := re.search(r"ROOTBD end id=(\d+) submip=(\w+) restarts=(\d+) tid=(\d+) snap=(\w+) at=(\S+) secs=(\S+) st=(\w+) inc=(\S+) lim=(\S+) can=(\w+) obj=(\S+) closed=(\w+) rows=(\d+) cols=(\d+)", l):
            h = H.get(m[1]); L.append(dict(submip=m[2] == "true", restarts=int(m[3]), snap=m[5] == "true", at=float(m[6]), secs=float(m[7]), st=m[8], lim=m[10], can=m[11] == "true", obj=m[12], closed=m[13] == "true", rows=int(m[14]), cols=int(m[15]), hit=h and h[0], hit_it=h and h[1], hit_ph=h and h[2]))
    with open(OUT, "a") as o: o.write(json.dumps(dict(p=p, th=th, tl=tl, status=js.get("status", "crash"), time=js.get("time"), lps=L)) + "\n")
    if f.stat().st_size > 5_000_000: f.unlink()
    print(p, js.get("status"), js.get("time"), len(L), len(H), flush=True)
with ThreadPoolExecutor(par) as x: list(x.map(one, P))
print("end")

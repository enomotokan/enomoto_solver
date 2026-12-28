#!/usr/bin/env python3
"""当方の前処理の後の問題を書き出す (診断 ENOMOTO_MIP_DEBUG_PRESOLVED_MPS、1T、畳み込みは止める)。python3 dump.py <先> <並列> <問題,…|all|coll>
coll = collection の残りで、元の問題の整数の列が 3 割以下・連続の列があり・非零 200 万以下 (coll.json。前処理で割合が動く分の余裕を取った)。
all = rel240c の 240 問 + P58 + 依頼に名前の出た問題。取った元の問題は、前からあったもの以外は消す (台の容量のため)。一覧は dump.jsonl (済んだ問題は飛ばす)"""
import gzip, json, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; C = MAIN / ".miplib_cache"; WT = Path("/home/user/es_bi"); sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
NAMED = ["rmatr200-p5", "map16715-04", "neos-5188808-nattai", "rmatr100-p10", "map10", "supportcase40", "sing44", "radiationm18-12-05", "neos-5093327-huahum", "supportcase12", "snp-02-004-104", "cost266-UUE", "neos-4954672-berkel"]
O, par = Path(sys.argv[1]), int(sys.argv[2]); O.mkdir(parents=True, exist_ok=True); had = {f.name for f in C.glob("*.mps")}; res = D / "dump.jsonl"
if sys.argv[3] == "all": P = list(dict.fromkeys(json.load(open(MAIN / "analysis/rel240c_20261204/problems.json"))["all"] + json.load(open(MAIN / "analysis/lcggain_20261208/p58.json")) + NAMED))
elif sys.argv[3] == "coll": P = json.load(open(D / "coll.json"))
else: P = sys.argv[3].split(",")
done = {json.loads(l)["problem"] for l in open(res)} if res.exists() else set()


def one(p):
    t0 = time.time(); r = dict(problem=p)
    try: src = rb.fetch(p, C)
    except Exception as e: return dict(r, status="fetch: " + repr(e)[:150])
    f = O / f"{p}.mps"; f.unlink(missing_ok=True); t0 = time.time(); st = "timeout"
    with open(O / f"{p}.log", "w") as lf:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(src), "--time-limit", "600", "--threads", "1"], stdout=lf, stderr=subprocess.STDOUT,
                              env=dict(os.environ, PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_FOLD="0", ENOMOTO_MIP_DEBUG_PRESOLVED_MPS=str(f)))
        while time.time() - t0 < 660:
            if f.exists(): st = "ok"; break
            if pr.poll() is not None: st = "exited"; break
            time.sleep(0.1)
        if pr.poll() is None: pr.kill(); pr.wait()
    w = round(time.time() - t0, 2)
    if st == "ok":
        with open(f, "rb") as a, gzip.open(f"{f}.gz", "wb", compresslevel=3) as b: shutil.copyfileobj(a, b)
        f.unlink()
    if src.name not in had: src.unlink(missing_ok=True)
    return dict(r, status=st, wall=w)


with ThreadPoolExecutor(par) as ex, open(res, "a") as o:
    for r in ex.map(one, [p for p in P if p not in done]): o.write(json.dumps(r) + "\n"); o.flush(); print(r, flush=True)

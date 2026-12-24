"""揺れの見積もり: 増える問題 (両方の腕の根が 120 秒で終わったもの) を種 2・3 でも回す: python3 seeds.py [分=100] → res_s2.jsonl・res_s3.jsonl (続きから)。
続けて toguru の根が延びた元を見るため、行の持ち上げを切った形 (昔の根の LP) を両方の腕 300 秒で 1 回回す → toguru_nolift.json。"""
import json, sys, time
import vbcount as V
from concurrent.futures import ThreadPoolExecutor
base = {r["problem"]: r for r in map(json.loads, open(V.OUT))}
P = [p for p, r in base.items() if r["vb"]["added_all"] and "def" in r and all(r[a]["status"] != "time_limit" for a in ("vb", "def"))]
if V.MARK.exists(): sys.exit("ほかの計測中")
V.MARK.write_text("what gapnow vbcount seeds\n"); V.atexit.register(lambda: V.MARK.unlink(missing_ok=True))
def job(ps):
    p, s = ps
    if time.time() - V.T0 > V.MIN * 60: return
    rec = dict(problem=p, sets=base[p]["sets"], seed=s); tmp = False
    try:
        mps, tmp = V.fetch(p)
        for a in ("vb", "def"): rec[a] = V.run(p, mps, a)
    except Exception as e: rec["error"] = repr(e)[:200]
    if tmp: mps.unlink(missing_ok=True)
    with V.LOCK:
        with open(V.D / f"res_s{s}.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
def left(s):
    f = V.D / f"res_s{s}.jsonl"; done = {json.loads(l)["problem"] for l in open(f)} if f.exists() else set()
    return [(p, s) for p in P if p not in done]
# 種ごとに分けて回す (同じ MPS を同時に取りに行かない)
for s in (2, 3):
    V.env0["ENOMOTO_T_MIP_SEED"] = str(s); V.FULL = V.ROOT.parent / f"gapnow_vb/s{s}"; V.FULL.mkdir(exist_ok=True)  # 種 1 のログは残す
    with ThreadPoolExecutor(4) as ex: list(ex.map(job, left(s)))
t = V.D / "toguru_nolift.json"
if not left(2) and not left(3) and not t.exists():
    V.env0.update(ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LIFTSPP="0"); V.TL = 300; V.FULL = V.ROOT.parent / "gapnow_vb/nolift"; V.FULL.mkdir(exist_ok=True); mps, tmp = V.fetch("neos-4763324-toguru")
    with ThreadPoolExecutor(2) as ex: r = list(ex.map(lambda a: V.run("neos-4763324-toguru", mps, a), ("vb", "def")))
    t.write_text(json.dumps(dict(vb=r[0], **{"def": r[1]})) + "\n")
print("対象", len(P), "rest", len(left(2)), len(left(3)))

"""最初の根のカットの終わりの LP (カットの行つき) と前処理の後の問題を書き出す: python3 rootdump.py 作業所 秒 並列 問題 ... (問題の代わりに @used・@hold で sets.json の組)
→ 作業所/root/<問題>.pre.mps・.lp.mps、root.jsonl (下界・手間だけ。並列なので秒は目安)。済みの問題は飛ばす。
環境 FORMUP=all などを付けて呼ぶと、特別な手 (ENOMOTO_MIP_FORMUP) を入れた根の終わりの下界だけを root_<値>.jsonl に書く (MPS は書かない)。
1T・種 1・ENOMOTO_MIP_FORMSTAGE=x (最初の根のカットの終わりで終える)。カットの LP は 1 回ごとに書かれるので、新しい 2 つだけ残す。"""
import glob, json, os, shutil, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; W, TL, J = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]); out = W / "root"; out.mkdir(exist_ok=True)
FU = os.environ.get("FORMUP"); RJ = D / (f"root_{FU}.jsonl" if FU else "root.jsonl"); sets = json.load(open(D / "sets.json")); P = [q for p in sys.argv[4:] for q in (sets[p[1:]] if p[0] == "@" else [p])]
done = {json.loads(l)["p"] for l in open(RJ)} if (RJ).exists() else set(); lock = threading.Lock()
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(R / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_FORMSTAGE="x", ENOMOTO_MIP_FINALDROP="0", ENOMOTO_T_MIP_SEED="1")
def f(p):
    t = W / "tmp" / p; shutil.rmtree(t, ignore_errors=True); t.mkdir(parents=True); pre = out / f"{p}.pre.mps"; pre.unlink(missing_ok=True); t0 = time.time(); kill = None
    e = base | dict(ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(pre), ENOMOTO_MIP_DEBUG_DUMP_CUT_LP=str(t))
    if FU: e = base | dict(ENOMOTO_MIP_FORMUP=FU)
    q = subprocess.Popen(["python3.13", str(R / "analysis/rel240g_20261228/worker.py"), "ours", f"{W}/mps/{p}.mps.gz", TL, "1", "1e-4"], env=e, stdout=open(t / "o", "w"), stderr=open(t / "e", "w"), cwd="/")
    lps = lambda: sorted(t.glob("cutlp_*_Optimal.mps"), key=os.path.getmtime)
    while q.poll() is None:
        time.sleep(.3)
        for x in lps()[:-2]: x.unlink(missing_ok=True); x.with_suffix(".bas").unlink(missing_ok=True)
        for x in t.glob("cutlp_*"):
            if "Optimal" not in x.name and x.suffix == ".mps" and time.time() - x.stat().st_mtime > 30: x.unlink(missing_ok=True)
        if time.time() - t0 > float(TL) * 1.3 + 30: q.kill(); kill = True
    log = open(t / "e", errors="replace").read().splitlines(); r = next((json.loads(l) for l in reversed(open(t / "o").read().splitlines()) if l.startswith("{")), dict(status="killed" if kill else "crash", err="\n".join(log[-3:])[-300:])); L = lps()
    if L: shutil.move(L[-1], out / f"{p}.lp.mps")
    keep = [l for l in log if "FORMUP" in l or "root LP" in l or "cut loop" in l or "restart" in l.lower()][:12]
    with lock: open(RJ, "a").write(json.dumps(dict(p=p, tl=TL, lp=bool(L), pre=pre.exists(), wall=round(time.time() - t0, 1), log=keep, result=r), ensure_ascii=False) + "\n")
    shutil.rmtree(t, ignore_errors=True); return p, r.get("status"), r.get("bound"), bool(L), round(time.time() - t0, 1)
with ThreadPoolExecutor(J) as E:
    for r in E.map(f, [p for p in P if p not in done and (W / f"mps/{p}.mps.gz").exists()]): print(*r, flush=True)

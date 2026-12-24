"""罰金の列を 0 に固定した問題を当方が解けるか (解き方は変えず、問題ファイルの側だけを変える): python3 pen0.py 形:種 ... [環境変数 TL=300, TH=1] → res_pen0.jsonl・logs/
形: pen6 = 費用 1e7 以上の連続列 6 本の上限を 0、pen16 = 費用 1e5 以上の 16 本、org = 元の問題 (同じ手順で書き直しただけ)。2 本ずつ同時。
版は ../gapnow_20261223/BUILD (作業木 es_gapnow)。"""
import atexit, gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); ARGS = sys.argv[1:]; sys.argv[1:] = []
import vbcount as V
WT = V.ROOT.parent / "es_gapnow"; W = V.FULL / "trento"; W.mkdir(exist_ok=True); LIM = {"pen6": 1e7, "pen16": 1e5, "org": float("inf")}
def make(k):
    import highspy
    o = W / f"trento1_{k}.mps"
    if not o.exists():
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(V.fetch("trento1")[0])); lp = h.getLp()
        J = [j for j in range(lp.num_col_) if int(lp.integrality_[j]) != 1 and lp.col_cost_[j] >= LIM[k]]
        for j in J: h.changeColBounds(j, 0.0, 0.0)
        h.writeModel(str(o)); print(k, "固定した列", len(J), flush=True)
    return o
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow trento1 pen0\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    TL, TH = os.environ.get("TL", "300"), os.environ.get("TH", "1"); jobs = [a.split(":") for a in ARGS]
    env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS=TH)
    for i in range(0, len(jobs), 2):
        pr = []
        for k, s in jobs[i:i + 2]:
            m = make(k); e = W / f"ours_{k}_s{s}_t{TH}.log"
            pr.append((k, s, e, subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(m), "--time-limit", TL, "--threads", TH], env=dict(env, ENOMOTO_T_MIP_SEED=s), stdout=subprocess.PIPE, stderr=open(e, "w"), text=True, cwd="/")))
        for k, s, e, q in pr:
            so, _ = q.communicate(); r = next((json.loads(l) for l in reversed(so.splitlines()) if l.startswith("{")), {"status": "crash"}); t = e.read_text(errors="replace")
            inc = [l.split("new incumbent ")[1] for l in t.splitlines() if "new incumbent " in l]
            with gzip.open(D / "logs" / f"{e.stem}.log.gz", "wt") as f: f.write(t)
            row = dict(form=k, seed=int(s), threads=int(TH), tl=float(TL), rc=q.returncode, **{x: r.get(x) for x in ("status", "objective", "bound", "nodes", "time")}, inc=inc)
            with open(D / "res_pen0.jsonl", "a") as f: f.write(json.dumps(row) + "\n")
            print(time.strftime("%H:%M:%S"), {**row, "inc": inc[:4] + inc[-2:]}, flush=True)

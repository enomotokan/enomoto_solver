"""PAIRROW の切 (off)・入 (in)・ecn を直列に回す: python3 drive.py <4|1> <区切りの分>。run_ab.py を 1 本ずつ呼び、続きから回る。
区切りの時刻を過ぎたら次の 1 本を始めない (走りの途中では切らない)。600 秒、種 4 を全問 → 種 5 → 種 6。
種 4 でどの腕も時間切れの問題は種 5・6 を省く。ecn は前処理が入と違う問題だけ (precount.jsonl)。swath3 は別のセッションが測るので除く。
腕の順は問題と種でずらす。種 4 は、前の 300 秒の計測で解けた走りのある問題を先にする"""
import glob, json, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent; W = "/home/user/es_onoff"; th = int(sys.argv[1]); end = time.time() + 60 * float(sys.argv[2])
OUT = D.parent / f"res_onoff_t{th}.jsonl"; ENV = {"off": "0", "in": "1", "ecn": "ecn"}
pc = {(r["p"], r["arm"]): r for r in map(json.loads, open(D / "precount.jsonl")) if r["threads"] == th}
PR = [p for p in (D.parent / "ecn23/problems.txt").read_text().split() if p != "swath3"]
arms = lambda p: ["off", "in"] + (["ecn"] if any(pc[p, "in"][k] != pc[p, "ecn"][k] for k in ("dump", "log")) else [])
old = {r["problem"] for f in glob.glob(str(D.parent / "res*.jsonl")) if "onoff" not in f for r in map(json.loads, open(f)) if r.get("threads", 1) == th and r["result"].get("status") == "optimal"}
PR.sort(key=lambda p: p not in old)
def done(): return {(r["problem"], r["seed"], r["tag"][:-1]): r["result"].get("status") for r in map(json.loads, open(OUT))} if OUT.exists() else {}
for s in (4, 5, 6):
    for i, p in enumerate(PR):
        A = arms(p); k = (i + s) % len(A); A = A[k:] + A[:k]; d = done()
        if s > 4 and all(d.get((p, 4, a)) == "time_limit" for a in A): continue
        for a in A:
            if (p, s, a) in d: continue
            if time.time() > end: print("区切り", p, s, a); sys.exit(0)
            with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
                json.dump([[p, "ours", s, 600, f"{a}{th}", {"ENOMOTO_MIP_PAIRROW": ENV[a], "THREADS": th}]], f); f.flush()
                subprocess.run([sys.executable, str(D.parent / "run_ab.py"), f.name, str(OUT), W], check=True)
print("全部終わり")

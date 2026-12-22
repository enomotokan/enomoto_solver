"""段 A からの見積もり: 当方の根の sub-MIP が HiGHS の solveSubMip の設定と同じ結果を出したら、最適値に届く時刻はいつになるか。
最適値を出した hsub のうち、(呼んだ時刻 + hsub の秒) が最小のものを取る。呼んだ時刻は当方の sub-MIP の書き出しの secs
(前処理の後からの秒) に、当方のログの「解き始めからの秒」との差 (TRSTAT の outer − solve) を足して直す。→ est_a.md"""
import glob, gzip, json, os, re
D = os.path.dirname(os.path.abspath(__file__))
G = {e["problem"]: e for e in json.load(open(os.path.join(D, "../gapsplit_20261221/summ.json")))}
B = {}
for f in glob.glob(os.path.join(D, "res_b_*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["arm"] == "def": B[r["problem"]] = r["t_opt"]
R = {}
for f in glob.glob(os.path.join(D, "res_a_*.jsonl")):
    for l in open(f):
        r = json.loads(l); R.setdefault(r["problem"], []).append(r)
out = ["| 問題 | 当方の既定で最適値まで s (段 B) | HiGHS 既定で最適値まで s | 当方の sub-MIP が hsub 並みなら s (どの sub-MIP) | 縮む s |", "|---|---|---|---|---|"]
for p, L in sorted(R.items()):
    opt = G[p]["obj_h"]; ok = lambda x: x is not None and abs(x - opt) <= 1e-6 * max(1, abs(opt))
    lines = gzip.open(os.path.join(D, "logs", f"{p}_ours.err.gz"), "rt").read().splitlines()
    tr = [l for l in lines if l.startswith("TRSTAT: tree start")]
    off = (float(re.search(r"outer ([0-9.]+)", tr[0])[1]) - float(re.search(r"solve ([0-9.]+)", tr[0])[1])) if tr else 0.0
    best = None
    for r in L:
        if r["what"] == "hsub" and not ok(r.get("incumbent")) and ok(r["result"].get("objective")):
            t = r["secs"] + off + r["result"]["time"]
            if best is None or t < best[0]: best = (t, r["sub"])
    if best is None: continue
    hd = next((r.get("topt_def") for r in L if r["what"] == "highs_norens"), None)
    tb = B.get(p)
    out.append(f"| {p} | {tb if tb is not None else '-'} | {hd[0] if hd else '-'} | {best[0]:.1f} (#{best[1]}) | {(tb - best[0]) if tb else float('nan'):.1f} |")
open(os.path.join(D, "est_a.md"), "w").write("\n".join(out) + "\n"); print("\n".join(out))

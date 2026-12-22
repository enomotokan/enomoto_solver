"""rootbound のログから根の段ごとの界を取り出す: python3 parse.py res.jsonl [...]
当方 (ENOMOTO_MIP_LOG=1 の stderr 全体):
  lp0 = 最初の `MIP: root LP <値>` (前処理の後の根の LP)、cut = 最初の `cut loop done ... obj A -> B` の B と回数・秒、
  rs = 再スタートごとの (根の LP, カットの後)、rb = 結果の root_bound、tree0 = 木に入った時刻
HiGHS (ログ全体): 表の行で Proc. が 0 のもの。lp0 = LpIters > 0 の最初の行の BestBound、cut = 再スタートより前の Proc. 0 の
  最後の行の BestBound (根の終わり)、rs = 再スタートの後の Proc. 0 の最後の行、t = その時刻"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
NUM = r"(-?[0-9.]+(?:e[-+]?[0-9]+)?)"
ROW = re.compile(r"^ ?([A-Za-z]?)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-9.]+)%\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([0-9.]+)s\s*$")
def ours(path):
    o = {"stages": []}
    cur = None
    for l in gzip.open(path, "rt"):
        m = re.match(r"^MIP: root LP " + NUM + r" \((\d+) iters, ([0-9.]+)s\)", l)
        if m: cur = {"lp": float(m[1])}; o["stages"].append(cur); continue
        m = re.match(r"^MIP: cut round (\d+): \d+ cuts .* obj " + NUM + r" \(([0-9.]+)s\)", l)
        if m and cur is not None: cur["rounds"] = int(m[1]) + 1; cur["t_last"] = float(m[3])
        m = re.match(r"^MIP: cut loop done: (\d+) cuts added, (\d+) in LP.* obj " + NUM + " -> " + NUM, l)
        if m and cur is not None and "cut" not in cur: cur["cut"] = float(m[4]); cur["inlp"] = int(m[2])
        m = re.match(r"^TRSTAT: tree start outer ([0-9.]+)", l)
        if m and cur is not None: cur["tree_at"] = float(m[1])
    return o
def highs(path):
    rows = []; seg = 0
    for l in gzip.open(path, "rt"):
        if "restarting" in l: seg += 1; continue
        m = ROW.match(l)
        if m:
            bb = m[6]
            rows.append(dict(seg=seg, proc=int(m[2]), bb=float(bb) if bb not in ("-inf", "inf") else None, lpit=int(m[12]), t=float(m[13]), inlp=int(m[10])))
    st = []
    for s in sorted({r["seg"] for r in rows}):
        r0 = [r for r in rows if r["seg"] == s and r["proc"] == 0 and r["bb"] is not None]
        if not r0: continue
        lp = [r for r in r0 if r["lpit"] > 0]
        st.append({"lp": (lp or r0)[0]["bb"], "cut": r0[-1]["bb"], "t": r0[-1]["t"], "inlp": r0[-1]["inlp"]})
    return {"stages": st}
if __name__ == "__main__":
    R = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
    for r in R:
        lg = D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}_{r['solver']}.log.gz"
        o = (ours if r["solver"] == "ours" else highs)(lg)
        res = r["result"]
        st = " | ".join(f"LP {s['lp']:.6g} -> {s.get('cut', float('nan')):.6g}" + (f" ({s.get('rounds','?')} rd, {s.get('t_last', s.get('t')):.4g}s, inLP {s.get('inlp')})") for s in o["stages"])
        print(f"{r['tag']:8s} {r['problem']:18s} s{r['seed']} {r['solver']:5s} {res.get('status'):10s} {res.get('time', 0):7.1f} obj {res.get('objective')} bd {res.get('bound')} rb {res.get('root_bound')} || {st}")

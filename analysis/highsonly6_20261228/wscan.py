# 木の手間の見込み w (rr2_tree_work) と、その判定から後に実際にかかった手間の照らし合わせ。過去のログから 1 走 1 行 (いちばん後の根の終わりの判定) → wscan.jsonl.gz
# 使い方: python3 wscan.py 置き場…  (analysis/ からのパス)。集計は wsum.py
# 1 行: f, p, t, k 根の番号, w, why 見込みの出し方, s 縮み, c 費用, m 実測の費用か, r 再スタートしたか, e 判定までの経過 (1T 手間・4T 時計の秒), eo 木の始めの時計, lim 上限,
#       tk 終わりの手間の通算 (秒), T 終わりの時計, st 状態, dec この走の全部の根の終わりの判定 [[k, w, why, s, c, m, r, e, v], …] (v = 判定のたびの見込みの値), nl ノード上限か
import gzip, json, re, sys, time
from multiprocessing import Pool
from pathlib import Path
from rrscan import P, A, D
W = re.compile(r"^MIP: ROOTRESTART2 tree work: (\S+)s \((.*?); root LP (\S+), root bound (\S+), incumbent (\S+), cut loop (\S+)s, left (\S+)s\)")
E = re.compile(r"^MIP: ROOTRESTART2 end: next stage (\S+)s x shrink (\S+) vs restart cost (\S+)s \((\w+)\).*-> restart (\w+)")
TK = re.compile(r"^MIP: TICKS cpu \S+ total (\d+)")
SR = re.compile(r"solve returned (\w+) after (\S+)s \(time limit (\S+)s")
END = re.compile(r"solve_mip ends (\S+)s after")
TR = re.compile(r"TRSTAT: tree start outer (\S+)")
F = lambda x: float(x) if x not in ("inf",) else float("inf")
def why(x): return "elapsed" if x.startswith("RR2FIX") else x.replace(" after a restart, elapsed", "").strip()
def one(f):
    n = f.name; p = next((x for x in P if n.startswith(x)), None) or next((x for x in P if x in n), None)
    if p is None: return None
    m = re.search(r"_t(\d+)", n) or re.search(r"[_.-]t?(\d)t[_.-]", n); t = int(m[1]) if m else None
    dec = []; tw = None; k = 0; tk = T = st = lim = eo = None; nl = False
    try:
        for l in gzip.open(f, "rt", errors="replace"):
            if l.startswith("MIP: ROOTRESTART2"):
                if (m := W.match(l)): tw = m
                elif (m := E.match(l)) and tw: dec.append([k, float(m[1]), why(tw[2]), float(m[2]), float(m[3]), m[4] == "measured", m[5] == "true", float(tw[7]), float(tw[6]) if tw[6] != "NaN" else None, [tw[3], tw[4], tw[5]]])
            elif re.match(r"MIP: restart \d+ \(", l): k += 1
            elif (m := TK.match(l)): tk = int(m[1]) * 1e-9
            elif (m := SR.search(l)): st, lim = m[1], float(m[3])
            elif (m := END.search(l)): T = float(m[1])
            elif (m := TR.search(l)): eo = float(m[1])
            elif '"status"' in l and (m := re.search(r'"status": "(\w+)"', l)): nl |= m[1] == "node_limit"
    except (EOFError, OSError): return None
    if not dec: return None
    return dict(f=f"{f.parent.relative_to(A)}/{n}", p=p, t=t, eo=eo, lim=lim, tk=tk, T=T, st=st, dec=dec, nl=nl, k=k)
if __name__ == "__main__":
    tot = 0
    with Pool(4) as po, gzip.GzipFile(D / "wscan.jsonl.gz", "wb", mtime=0) as g:
        for d in sys.argv[1:]:
            fs = sorted((A / d).glob("*.gz")); t0 = time.time(); R = [r for r in po.imap(one, fs, 8) if r]
            for r in R: g.write((json.dumps(r) + "\n").encode())
            tot += len(R); print(d, len(fs), "本", len(R), "走", len({r["p"] for r in R}), "問、手間の行あり", sum(r["tk"] is not None for r in R), round(time.time() - t0, 1), "秒", flush=True)
    print("### 済み", tot)

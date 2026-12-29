# 過去のログから、根の再スタートの判定 (ROOTRESTART2 end) を 1 根 1 行に抜く → rrscan.jsonl.gz。使い方: python3 rrscan.py 置き場…  (analysis/ からのパス)
# 1 行: f 名前, p 問題, t スレッド, k 根の番号, w 次の段の見込み, s 縮み, c 費用, m 実測か, r 判定, n 固定の本数, N 整数列, o 木の始めの外側の秒, tr 木で使った秒 (木から再スタートしたらそこまで), rs その後に木から再スタートしたか, st 結び, T 全体の秒
import gzip, json, re, sys
from multiprocessing import Pool
from pathlib import Path
D = Path(__file__).parent; A = D.parent
P = sorted({f.name[:-4] for f in (A.parent / ".miplib_cache").glob("*.mps")} | {f.name[:-7] for f in (A.parent / ".miplib_cache").glob("*.mps.gz")}, key=len, reverse=True)
E = re.compile(r"ROOTRESTART2 end: next stage (\S+)s x shrink (\S+) vs restart cost (\S+)s \((\w+)\).*-> restart (\w+)")
M = re.compile(r"ROOTRESTART2 .*next stage .* vs restart cost (\S+)s \((\w+)\)")
Ck = re.compile(r"restart check: newly fixed (\d+), integer columns \d+, free at the root (\d+)")
Rs = re.compile(r"MIP: restart (\d+) \((\d+) of (\d+) integer.*\((\S+)s\)")
Tr = re.compile(r"TRSTAT: tree start outer (\S+) solve (\S+) restarts (\d+)")
End = re.compile(r"solve_mip ends (\S+)s after")
def one(f):
    n = f.name; p = next((x for x in P if x in n), None)
    if p is None: return []
    m = re.search(r"_t(\d+)", n) or re.search(r"[_.-]t?(\d)t[_.-]", n); t = int(m[1]) if m else None
    out = []; cur = None; ck = None; T = None; k = 0; tm = None
    try:
        for l in gzip.open(f, "rt", errors="replace"):
            if "MIP" not in l and "TRSTAT" not in l: continue
            if (m := Ck.search(l)): ck = (int(m[1]), int(m[2]))
            elif (m := E.search(l)):
                if cur is None or cur["k"] != k: cur = dict(f=f"{f.parent.parent.name}/{n}", p=p, t=t, k=k); out.append(cur)
                cur.update(w=float(m[1]), s=float(m[2]), c=float(m[3]), m=m[4] == "measured", r=m[5] == "true", n=ck and ck[0], N=ck and ck[1])
            elif (m := M.search(l)) and m[2] == "measured" and out and out[-1]["k"] == k - 1 and "c1" not in out[-1]: out[-1]["c1"] = float(m[1])
            elif (m := Tr.search(l)):
                tm = (float(m[1]), float(m[2]))
                if cur and cur["k"] == k: cur["o"] = tm[0]
            elif l.startswith("MIP: restart ") and (m := Rs.search(l)):
                if cur and cur["k"] == k:
                    cur["n1"] = int(m[2])
                    if tm: cur["tr"] = float(m[4]) - tm[1]; cur["rs"] = True
                k += 1; tm = None
            elif (m := End.search(l)): T = float(m[1])
    except (EOFError, OSError): return []
    for r in out: r["T"] = T
    if out and T and "o" in out[-1] and "tr" not in out[-1] and out[-1]["k"] == k: out[-1]["tr"] = T - out[-1]["o"]
    return out
if __name__ == "__main__":
    import time
    tot = 0
    with Pool(4) as po, gzip.GzipFile(D / "rrscan.jsonl.gz", "wb", mtime=0) as g:
        for d in sys.argv[1:]:
            fs = sorted((A / d).glob("*.gz")); t = time.time(); n = 0
            for o in po.imap(one, fs, 4):
                for r in o: n += 1; g.write((json.dumps(r) + "\n").encode())
            tot += n; print(d, len(fs), "本", n, "行", round(time.time() - t, 1), "秒", flush=True)
    print("### 済み", tot, "行")

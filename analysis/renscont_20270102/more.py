"""既存ログから RENS (more nodes) の続きの成果を数える: python3 more.py 出力.jsonl [ディレクトリの正規表現]。1 行 = 続き 1 回 (外側の根、深さ 0)。"""
import glob, gzip, json, os, re, sys
from multiprocessing import Pool
A = re.compile(r"^MIP:   RENS \(more nodes\): resuming the paused (\w+) sub-MIP at (\d+) nodes \(objective (None|Some\(([-\d.e]+)\)).*node limit (\d+) -> (\d+), time limit ([\d.]+)s, cutoff (\S+)")
B = re.compile(r"^MIP:   sub-MIP \(resumed\): status (\w+), nodes (\d+) .*objective (None|Some\(([-\d.e]+)\)), ([\d.]+)s")
C = re.compile(r"^MIP: root heuristic RENS \(more nodes\): (.+?) \(([\d.]+)s\)"); F = re.compile(r"sub-MIP.*?: (\d+) free columns of (\d+)|parallel sub-MIP started \(RENS\): (\d+) free columns of (\d+)")
T = re.compile(r"after root heuristics: incumbent \S+ \(([\d.]+)s\)")
def one(f):
    try: L = gzip.open(f, "rt", errors="replace").read().splitlines()
    except Exception: return []
    o = []; fr = None; r = None
    for l in L:
        if "free columns of" in l and (m := F.search(l)): g = [x for x in m.groups() if x]; fr = (int(g[0]), int(g[1]))
        if m := A.match(l): r = dict(f=f, par=m[1] == "parallel", n0=int(m[2]), z0=m[3] != "None", cut=m[8], free=fr, tl=float(m[7]))
        elif r and (m := B.match(l)): r |= dict(st=m[1], n=int(m[2]), z=m[3] != "None", secs=float(m[5]))
        elif r and (m := C.match(l)): r["out"] = m[1]; o.append(r)
        elif r and (m := T.search(l)): r["Hend"] = float(m[1]); r = None
    return o
if __name__ == "__main__":
    rx = re.compile(sys.argv[2] if len(sys.argv) > 2 else r"_(2026122|2026123|2027)"); ds = [d for d in glob.glob("analysis/*") if rx.search(d)]
    fs = [f for d in ds for f in glob.glob(d + "/**/*.log.gz", recursive=True)]
    with Pool(3) as p, open(sys.argv[1], "w") as h:
        k = 0
        for o in p.imap_unordered(one, fs, 50):
            for r in o: h.write(json.dumps(r) + "\n"); k += 1
    print(len(ds), len(fs), k)

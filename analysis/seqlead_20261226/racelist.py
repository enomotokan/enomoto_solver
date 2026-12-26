"""手元に残る 1T のログから、根の LP で尺度の競いが走った見込みの問題を拾う (反復 > 上限 L = max(100, (行 + 列) / 2))。python3 racelist.py > racelist.json
MIPLIB 2017 の benchmark 240 問と P58 だけ。大きさの条件 (G5SEQ_SIZE) と基底の有無は見ていないので、多めに出る (本当に走ったかは計測のログの G5SEQ の行で確かめる)"""
import glob, gzip, json, os, re, sys
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P = {re.sub(r"\.mps(\.gz)?$", "", l.strip()) for l in open(f"{R}/analysis/coll2017_20261219/raw/benchmark-v2.test") if l.strip()}
P58 = {p[0] for p in json.load(open(f"{R}/analysis/acfix_20261226/pairs_p58_t1.json"))["pairs"]}
U = sorted(P | P58, key=len, reverse=True); seen, C = set(), {}
for f in glob.glob(f"{R}/analysis/*_202612[12]*/**/*.log.gz", recursive=True):
    b = os.path.basename(f)
    if re.search(r"_t[248](_|\.)|_4t|t4", b + f.split("/")[-2]): continue
    p = next((q for q in U if re.search(r"(^|_)" + re.escape(q) + r"(_|\.)", b)), None)
    if not p: continue
    try: t = gzip.open(f, "rt", errors="replace").read(3000000)
    except Exception: continue
    for m in re.finditer(r"MIP: root LP \S+ \((\d+) iters, ([\d.]+)s\)\n(?:.*\n){0,3}?MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", t):
        it, s, r, c, z = int(m[1]), float(m[2]), int(m[3]), int(m[4]), int(m[5]); seen.add(p)
        if it > max(100, (r + c) / 2) and (p not in C or it > C[p]["iters"]): C[p] = dict(iters=it, end=s, rows=r, cols=c, nnz=z)
json.dump(dict(cand=C, seen=sorted(seen), unseen=sorted((P | P58) - seen), p58=sorted(P58)), sys.stdout, indent=0)

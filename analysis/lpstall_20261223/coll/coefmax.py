"""lpstall の coll2017 の問題選び (NODECUTS の依頼、FMjE): coll2017 (analysis/coll2017_20261219/problems.json の all) から P58
(analysis/lcggain_20261208/p58.json) と neos-4413714-turia を除き、元の MPS の制約の行の係数の最大 |a_ij| (目的の行を除く) を数える。
MPS は https://miplib.zib.de/WebData/instances/<名前>.mps.gz から流し読みし、保存しない (手元の .miplib_cache にあればそれを読む)。
python3 coefmax.py > coefmax.jsonl (続きから回る: 既にある行は飛ばす)"""
import gzip, io, json, os, sys, urllib.request
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]
allp = json.load(open(ROOT / "analysis/coll2017_20261219/problems.json"))["all"]
p58 = json.load(open(ROOT / "analysis/lcggain_20261208/p58.json"))
p58 = set(p58 if isinstance(p58, list) else p58.get("problems", p58))
skip = p58 | {"neos-4413714-turia"}
out = D / "coefmax.jsonl"
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
def stats(lines):
    sec = None; obj = None; amax = 0.0; nnz = 0
    for raw in lines:
        l = raw.decode("latin-1") if isinstance(raw, bytes) else raw
        if not l.strip() or l.startswith("*"): continue
        if not l[0].isspace():
            sec = l.split()[0].upper(); continue
        t = l.split()
        if sec == "ROWS":
            if t[0].upper() == "N" and obj is None: obj = t[1]
        elif sec == "COLUMNS":
            if len(t) >= 3 and t[1] == "'MARKER'": continue
            for k in range(1, len(t) - 1, 2):
                if t[k] == obj: continue
                try: a = abs(float(t[k + 1]))
                except ValueError: continue
                nnz += 1
                if a > amax: amax = a
        elif sec in ("RHS", "BOUNDS", "RANGES", "ENDATA"):
            if sec == "ENDATA": break
    return amax, nnz
for p in allp:
    if p in skip or p in done: continue
    loc = ROOT / ".miplib_cache" / f"{p}.mps"
    try:
        if loc.exists():
            with open(loc, "rb") as f: amax, nnz = stats(f)
        else:
            with urllib.request.urlopen(f"https://miplib.zib.de/WebData/instances/{p}.mps.gz", timeout=600) as r:
                amax, nnz = stats(gzip.GzipFile(fileobj=r))
        rec = {"problem": p, "amax": amax, "nnz": nnz}
    except Exception as e:
        rec = {"problem": p, "error": str(e)[:200]}
    with open(out, "a") as f: f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)

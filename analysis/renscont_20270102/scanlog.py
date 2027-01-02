"""ログから、最初の根の「発見法の段」の秒とサブ MIP の秒を読む: python3 scanlog.py 出力.jsonl ディレクトリ... (既存ログの集計と、新しい数えの両方に使う)
H = 根の発見法の段 (ROOTCAP h の行の時刻 → 最初の after root heuristics)。S = その中のサブ MIP の秒 = サブ MIP を解く発見法の秒の和
+ 並列のサブ MIP を待つ秒 (H から全部の発見法の秒を引いた残り。待ちの間の PAR4ROLE も入る)。R = 根の終わり (最初の木の始まり)。"""
import gzip, json, os, re, sys, glob
from multiprocessing import Pool
SUB = ("RENS", "RINS", "root reduced cost", "LP face", "locks", "clique", "vbounds", "local branching", "crossover")
rx = {k: re.compile(v) for k, v in dict(cap=r"ROOTCAP h: root heuristics budget .*?, ([\d.]+)s\)$", aft=r"after root heuristics: incumbent (\S+) \(([\d.]+)s\)", heu=r"root heuristic (.+?): (.+) \(([\d.]+)s\)$",
      tree=r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+) restarts (\d+)", start=r"parallel sub-MIP started \((.+?)\): (\d+) free columns of (\d+)", par=r"  parallel sub-MIP \((.+?)\): status (\w+), nodes (\d+), objective (\S+), ([\d.]+)s",
      res=r"sub-MIP \(resumed\): status (\w+), nodes (\d+) .*objective (\S+), ([\d.]+)s", seq=r"  sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (.+?), bound .*?, ([\d.]+)s").items()}
def one(f):
    r = dict(f=f, heur=[], subs=[]); start = None
    try: fh = (gzip.open if f.endswith("gz") else open)(f, "rt", errors="replace")
    except OSError: return None
    try:
        for l in fh:
            l = l.rstrip("\n")
            if "MIP" not in l and not l.startswith("TRSTAT") and not l.startswith("{"): continue
            if l.startswith("{"):
                try: r["result"] = {k: json.loads(l).get(k) for k in ("status", "time", "objective", "bound", "nodes")}
                except ValueError: pass
                continue
            if "tree" in r: continue
            if "Hend" not in r:
                if start is None and (m := rx["cap"].search(l)): start = float(m[1]); r["H0"] = start; continue
                if start is None: continue
                if m := rx["heu"].search(l): r["heur"].append((m[1], m[2], float(m[3]))); continue
                for k in ("start", "par", "res", "seq"):
                    if m := rx[k].search(l): r["subs"].append((k,) + m.groups()); break
                if m := rx["aft"].search(l): r["Hend"] = float(m[2]); r["inc"] = m[1]; continue
            if m := rx["tree"].search(l): r["tree"] = float(m[2]); r["nrest"] = int(m[3])
    except (OSError, EOFError): pass
    if "Hend" not in r: return None
    H = r["Hend"] - r["H0"]; sub = sum(s for n, _, s in r["heur"] if n.startswith(SUB)); oth = sum(s for n, _, s in r["heur"] if not n.startswith(SUB))
    r["par"] = any(s[0] in ("start", "par") for s in r["subs"]); r["wait"] = max(0.0, H - sub - oth) if r["par"] else 0.0
    r["S"] = sub + r["wait"]; r["R"] = r.get("tree", r["Hend"]); r["share"] = r["S"] / max(r["R"], 1e-9); return r
if __name__ == "__main__":
    fs = [f for d in sys.argv[2:] for f in glob.glob(d + "/**/*.log.gz", recursive=True) if "highs" not in os.path.basename(f).lower()]
    with Pool(3) as p, open(sys.argv[1], "w") as o:
        n = 0
        for r in p.imap_unordered(one, fs, 20):
            if r: o.write(json.dumps(r) + "\n"); n += 1
    print(len(fs), "本のうち", n, "本を読んだ")

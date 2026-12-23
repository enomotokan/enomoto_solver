"""WS と同じ版の def の比べ: python3 fxsumm2.py <基準の腕> <比べる腕> res_*.jsonl ...
腕は tag の 2 番目 (fx_<腕>_t1)。種 1 の基準は def66 (66ad4fb567)、種 2・3 は def (同じ版)。基準の腕に def66 を渡すと、種 1 は def66、ほかの種は def を基準にする。
最初の根 (restarts 0) の ROOTRESTART2 の判定 (cut round・heur resume check・end) の並びを def と比べ、
並びの最後の結果 (最初の根で再スタートしたか) が変わった組・並びだけ違う組・同じ組に分けて (秒+10) の幾何平均の比を出す"""
import gzip, json, math, re, sys, collections
from pathlib import Path
D = Path(__file__).resolve().parent
DEC = re.compile(r"^MIP: ROOTRESTART2 (end|heur resume check|cut round[^:]*): .*-> restart (true|false)")
RS = re.compile(r"^MIP: restart \d+ \(")
def first_root(lg):
    seq, n = [], 0
    try:
        for x in gzip.open(lg, "rt", errors="replace"):
            if RS.match(x): n += 1
            m = DEC.match(x)
            if m and n == 0: seq.append(m[1][0] + m[2][0])
    except OSError: return None, None
    return seq, n
base, arm = sys.argv[1], sys.argv[2]
R = collections.defaultdict(dict)
for f in sys.argv[3:]:
    for l in open(f):
        r = json.loads(l); res = r["result"]; a = r["tag"].split("_")[1]
        t = res["time"] if res.get("status") in ("optimal", "infeasible") else r["tl"]
        seq, n = first_root(D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz")
        R[(r["problem"], r["seed"])][a] = (t, seq, n, res.get("nodes"))
g = lambda L: math.exp(sum(L) / len(L)) if L else float("nan")
grp = collections.defaultdict(list); allr = []
for k, v in sorted(R.items()):
    b = base if base in v else "def"
    if b not in v or arm not in v: continue
    (tb, sb, nb, _), (ta, sa, na, _) = v[b], v[arm]
    endb = bool(sb) and sb[-1][1] == "t"; enda = bool(sa) and sa[-1][1] == "t"
    kind = "変わった" if endb != enda else ("並びだけ違う" if sb != sa else "同じ")
    lr = math.log((ta + 10) / (tb + 10)); grp[kind].append(lr); allr.append(lr)
    print(f"{k[0]:22s} s{k[1]} {b}: {tb:6.1f} {''.join(sb or ['-'])} 再{nb} | {arm}: {ta:6.1f} {''.join(sa or ['-'])} 再{na} | 比 {math.exp(lr):.2f} {kind}")
print(f"全 {len(allr)} 組 {g(allr):.3f} | " + " | ".join(f"{k} {len(L)} 組 {g(L):.3f}" for k, L in grp.items()))

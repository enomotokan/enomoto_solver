"""試し (cut selection probe) の回数と手間が PROBE_SEPWORK で変わった問題: python3 swtab.py <run.py の出力.jsonl> [腕A 腕B (既定 def sw)]
ログの「cut selection probe: compared at N rounds (理由), probe wall」と「TIMEDEP c: probe work W of budget B」の並びを突き合わせる。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; a, b = sys.argv[2:4] if len(sys.argv) > 3 else ("def", "sw")
T = {}
for r in map(json.loads, open(sys.argv[1])): T.setdefault(r["p"], {})[r["arm"]] = r
def probe(r):
    s = gzip.open(D / "logs" / f"{r['p']}_{r['arm']}_s{r['seed']}_t{r['threads']}_tl{r['tl']}.log.gz", "rt", errors="replace").read()
    c = re.findall(r"cut selection probe: compared at (\d+) rounds(?: \(([^)]*)\))?.*?probe wall ([\d.]+)s", s); w = re.findall(r"TIMEDEP c: probe work ([\d.]+) of budget ([\d.]+)", s)
    # 選んだ側 (「cut selection probe (6 rounds): default … -> pool (rule …)」)。秒の入らない所だけ
    f = re.findall(r"^MIP: cut selection probe.*?-> (\w+)", s, re.M)
    return [(int(n), y) for n, y, _ in c], sum(float(x[2]) for x in c), [(float(x), float(y)) for x, y in w], f
n = ch = 0
for p, d in T.items():
    if a not in d or b not in d: continue
    n += 1; A, B = probe(d[a]), probe(d[b])
    if A[0] == B[0] and A[3] == B[3]: continue
    ch += 1; print(f"{p:22s} {a} {A[0][:3]} {A[1]:.1f}s 手間 {A[2][:2]} | {b} {B[0][:3]} {B[1]:.1f}s 手間 {B[2][:2]} | {d[a]['result'].get('time'):.1f} → {d[b]['result'].get('time'):.1f} 秒 {d[b]['result']['status']}")
    if A[3] != B[3]: print("   ", A[3][:2], "→", B[3][:2])
print(f"{n} 問中、試しの回数か止まり方が変わった問題 {ch}")

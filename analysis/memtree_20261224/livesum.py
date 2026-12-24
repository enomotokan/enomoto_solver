"""memlive.py の写しのまとめ。python3 livesum.py <写し> <.so> [上位 30]: 確保した自前の行 (src/ の一番内側) と、その外側の行ごとに、MB・持つスレッドの数・スレッドあたりの最大。"""
import collections, re, shutil, subprocess, sys, glob
L = open(sys.argv[1]).read().splitlines(); SO = sys.argv[2]; TOP = int(sys.argv[3]) if len(sys.argv) > 3 else 30
sym = shutil.which("llvm-symbolizer") or sorted(glob.glob("/usr/lib/llvm-*/bin/llvm-symbolizer"))[-1]
rows = [l.split() for l in L[1:]]; adr = sorted({a for r in rows for a in r[2:] if len(a) < 12})
o = subprocess.run([sym, "--obj=" + SO, "--inlines", "--no-demangle", "--relativenames"], input="\n".join(hex(int(a, 16) - 1) for a in adr) + "\n", capture_output=True, text=True).stdout
loc = {}
for a, b in zip(adr, o.split("\n\n")):
    x = b.strip().splitlines(); fr = []
    for fn, ln in zip(x[::2], x[1::2]):
        m = re.search(r"(src/[\w/]+\.rs):(\d+)", ln)
        if m and "/rustc/" not in ln and "registry" not in ln and "library/" not in ln and m[1] != "src/lib.rs": fr.append(f"{m[1][4:]}:{m[2]}")
    loc[a] = fr
g = collections.Counter(); th = collections.defaultdict(collections.Counter); tt = collections.Counter()
for r in rows:
    ch = [f for a in r[2:] for f in loc.get(a, [])]; k = " < ".join(ch[:3]) or "?"
    g[k] += int(r[0]); th[k][r[1]] += int(r[0]); tt[r[1]] += int(r[0])
print(L[0], "合計 MB", round(sum(g.values()) / 1e6)); print("スレッドごと (確保した側) MB", [(t, round(v / 1e6)) for t, v in tt.most_common(12)])
for k, v in g.most_common(TOP): print(f"{v/1e6:8.1f} MB  スレッド {len(th[k])} (最大 {max(th[k].values())/1e6:.1f})  {k}")

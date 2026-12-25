"""livesum.py と同じ写しを、持ち主の行 (一番内側の自前の行) だけ・外側の n 段だけでまとめる。python3 livegroup.py <写し> <.so> [段 1] [上位 40]"""
import collections, re, shutil, subprocess, sys, glob
L = open(sys.argv[1]).read().splitlines(); SO = sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 else 1; TOP = int(sys.argv[4]) if len(sys.argv) > 4 else 40
sym = shutil.which("llvm-symbolizer") or sorted(glob.glob("/usr/lib/llvm-*/bin/llvm-symbolizer"))[-1]
rows = [l.split() for l in L[1:]]; adr = sorted({a for r in rows for a in r[2:] if len(a) < 12})
o = subprocess.run([sym, "--obj=" + SO, "--inlines", "--no-demangle", "--relativenames"], input="\n".join(hex(int(a, 16) - 1) for a in adr) + "\n", capture_output=True, text=True).stdout
loc = {}
for a, b in zip(adr, o.split("\n\n")):
    x = b.strip().splitlines(); fr = []
    for ln in x[1::2]:
        m = re.search(r"(src/[\w/]+\.rs):(\d+)", ln)
        if m and "/rustc/" not in ln and "registry" not in ln and "library/" not in ln and m[1] != "src/lib.rs": fr.append((m[1][4:], m[2]))
    loc[a] = fr
g = collections.Counter(); fl = collections.Counter()
for r in rows:
    ch = [f for a in r[2:] for f in loc.get(a, [])]; b = int(r[0])
    fl[ch[0][0] if ch else "?"] += b
    # 同じ行の繰り返しを畳み、持ち主のファイルを出た最初の行から外側へ N 段
    k = [f"{a}:{l}" for a, l in ch]; k = [x for i, x in enumerate(k) if i == 0 or x != k[i - 1]]
    out = next((i for i, (a, _) in enumerate(ch) if a != ch[0][0]), None) if ch else None
    q = [f"{a}:{l}" for a, l in ch[out:out + N]] if out is not None else k[-1:]
    g[(ch[0][0] if ch else "?") + " <- " + " < ".join(q)] += b
print("ファイルごと", [(k, round(v / 1e6)) for k, v in fl.most_common(14)])
for k, v in g.most_common(TOP): print(f"{v/1e6:8.1f} MB  {k}")

"""perf.data の標本 (自身の時間) を、_core の中の元のファイル:行 (インライン展開の一番内側) と、その行を含む関数 (インラインの外側から 2 段) ごとに数える。
python srcline.py perf.data _core.so [上位の数] → 割合の多い順に「% ファイル:行 (関数)」。標本の番地を addr2line -i -f で戻す (perf の srcline は戻らなかった)"""
import collections, re, subprocess, sys
P = "/usr/lib/linux-tools/6.8.0-155-generic/perf"
data, so = sys.argv[1], sys.argv[2]
k = int(sys.argv[3]) if len(sys.argv) > 3 else 40
tot = 0
cnt = collections.Counter()
base = None
# 標本ごとに 1 行 (-G: 呼び出しの鎖を出さない)。記号 + ずれ から .so の中の番地を作る
out = subprocess.run([P, "script", "-G", "-i", data, "-F", "ip,sym,symoff,dso"], capture_output=True, text=True).stdout
syms = {}
for l in subprocess.run(["nm", "--defined-only", so], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 3:
        syms.setdefault(p[2], int(p[0], 16))
for l in out.splitlines():
    l = l.strip()
    if not l:
        continue
    tot += 1
    m = re.match(r"([0-9a-f]+)\s+(\S+)\+0x([0-9a-f]+)\s+\((.*)\)", l)
    if not m or "_core" not in m.group(4):
        cnt["(_core の外) " + (m.group(2) if m else "?")] += 1
        continue
    s = syms.get(m.group(2))
    if s is None:
        cnt["(記号なし) " + m.group(2)[:60]] += 1
        continue
    cnt[s + int(m.group(3), 16)] += 1
addrs = [a for a in cnt if isinstance(a, int)]
# addr2line -i は 1 番地に複数の (関数, 行) を出すので、-a で番地を区切りに出させる
res = subprocess.run(["addr2line", "-e", so, "-i", "-f", "-C", "-a"], input="\n".join(hex(a) for a in addrs) + "\n", capture_output=True, text=True).stdout
by = collections.Counter()
cur, frames = None, []
def flush():
    if cur is None:
        return
    # このリポジトリの src の中の一番内側の行に付ける (標準ライブラリの中の行は、それを呼んだリポジトリの行に寄せる)。無ければ一番内側
    own = [i for i, (_, loc) in enumerate(frames) if "/es_hot/src/" in loc or "/enomoto_solver/src/" in loc]
    j = own[0] if own else 0
    inner = frames[j] if frames else ("?", "?")
    outer = [f for f, _ in frames[j + 1:j + 2]]
    by[(re.sub(r".*/(es_hot|enomoto_solver)/src/", "src/", inner[1]), re.sub(r"<_core::simplex::mip_lp::TwoStageLp>", "", inner[0])[:70], " < ".join(x[:50] for x in outer))] += cnt[cur]
pairs = res.splitlines()
i = 0
while i < len(pairs):
    l = pairs[i]
    if l.startswith("0x"):
        flush(); cur = int(l, 16); frames = []; i += 1; continue
    fn = l; loc = pairs[i + 1] if i + 1 < len(pairs) else "?"
    frames.append((fn, re.sub(r" \(discriminator \d+\)", "", loc)))
    i += 2
flush()
for key, c in cnt.items():
    if not isinstance(key, int):
        by[(key, "", "")] += c
print(f"標本 {tot}")
for (loc, fn, outer), c in by.most_common(k):
    print(f"{100*c/tot:5.2f}% {loc}  [{fn}] < {outer}")

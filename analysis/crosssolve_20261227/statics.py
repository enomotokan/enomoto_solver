"""求解をまたいで残る静的変数の洗い出し。

  python3 statics.py 版の作業木 [共有ライブラリ スレッド数]

1. 宣言を数える: thread_local・static を種類ごとに分ける (環境変数の控え、関数・表の定数、それ以外)。
2. 共有ライブラリを渡すと、P58 の小さい問題と広い係数の種を解く前後で .data・.bss の中身を比べ、変わったもの (残るもの) の名前を出す。
   呼び出し箇所ごとの控え `V` など (OnceLock) は数だけ。
"""
import ctypes, glob, os, re, subprocess, sys
from collections import Counter
root = sys.argv[1]
os.chdir(root)
kind = Counter(); val = []
for f in sorted(glob.glob('src/**/*.rs', recursive=True)):
    if 'legacy' in f: continue
    L = open(f).read().split('\n'); tl = 0; depth = 0
    for i, l in enumerate(L):
        s = l.strip()
        if s.startswith('//'): continue
        if re.search(r'thread_local!\s*\{', l): tl = 1; depth = 0
        m = re.match(r'(?:#\[.*\]\s*)?(?:pub(?:\([\w: ]+\))?\s+)?static\s+(mut\s+)?([A-Z_a-z0-9]+)\s*:\s*(.*)', s)
        if m:
            b = ' '.join(x.strip() for x in L[i:i + 8])
            if tl: k = 'thread_local'
            elif m[1]: k = 'static mut'
            elif re.search(r'(OnceLock|LazyLock|OnceCell)<', m[3]): k = 'OnceLock'
            elif re.search(r'Atomic', m[3]): k = 'Atomic'
            elif re.search(r'Mutex|RwLock', m[3]): k = 'Mutex・RwLock'
            else: k = '変わらない表'
            kind[k] += 1
            if k not in ('変わらない表',): val.append((k, f[4:], i + 1, m[2]))
        if tl:
            depth += l.count('{') - l.count('}')
            if depth <= 0: tl = 0
print('宣言', dict(kind), '合計', sum(kind.values()))
if len(sys.argv) > 2:
    so, th = sys.argv[2], int(sys.argv[3])
    sys.path.insert(0, '/home/user/enomoto_solver/scripts')
    import lp_fuzz_wide as W
    from enomoto_solver import benchmark_highs as bh
    from pathlib import Path
    os.environ['ENOMOTO_MIP_THREADS'] = str(th)
    def solve(n): bh._read_our_model(Path(f'/home/user/enomoto_solver/.miplib_cache/{n}.mps'))[0].solve(None, False, 5.0, 1e-4, None, th)
    base = next(int(l.split('-')[0], 16) for l in open('/proc/self/maps') if '_core.abi3.so' in l)
    rng = []
    for l in subprocess.run(['readelf', '-SW', so], capture_output=True, text=True).stdout.splitlines():
        m = re.search(r'\.(data|bss)\s+\w+\s+([0-9a-f]+) [0-9a-f]+ ([0-9a-f]+)', l)
        if m: rng.append((int(m[2], 16), int(m[2], 16) + int(m[3], 16)))
    S = []
    for l in subprocess.run(['nm', '-S', '-C', so], capture_output=True, text=True).stdout.splitlines():
        m = re.match(r'([0-9a-f]+) ([0-9a-f]+) [bdBD] (.*)', l)
        if m and '_core::' in m[3] and '__RUST_STD_INTERNAL' not in m[3] and any(a <= int(m[1], 16) < b for a, b in rng): S.append((int(m[1], 16), int(m[2], 16), m[3]))
    snap = {s: ctypes.string_at(base + s[0], s[1]) for s in S}
    for s in (9003893, 802, 40): W.ours(W.gen(s, True))
    for n in 'p0201 fiber misc07 neos-3083819-nubu graph20-20-1rand roll3000 10teams neos-960392'.split(): solve(n)
    ch = [s[2] for s in S if ctypes.string_at(base + s[0], s[1]) != snap[s]]
    one = [c for c in ch if re.search(r'::(V|F|M|E|L|C|W|ENV|ON|MODE|INTERNED)$', c)]
    print('残った控え (OnceLock など)', len(one)); print('残った値', len(ch) - len(one))
    for c in sorted(set(ch) - set(one)): print('  ', c)

"""ROOTRESTART2 の判定 (cut round・heur resume check・end) の並びと、根の再スタートの回数をログから拾う:
python3 rr2seq.py <ログ.gz> ...  → 1 行 1 ログ: ファイル名、再スタートの回数 (TRSTAT の restarts の最大)、判定の並び (種類の頭文字 + t/f)"""
import gzip, re, sys
D = re.compile(r"^MIP: ROOTRESTART2 (end|heur resume check|cut round[^:]*): next stage ([0-9.]+)s x shrink ([0-9.eE+-]+).*-> restart (true|false)")
R = re.compile(r"restarts (\d+)")
for f in sys.argv[1:]:
    seq, rmax = [], 0
    for l in gzip.open(f, "rt", errors="replace"):
        m = D.match(l)
        if m:
            seq.append(f"{m.group(1)[0]}{m.group(4)[0]}({float(m.group(2)):.0f}s,{float(m.group(3)):.3f})")
        if l.startswith("TRSTAT"):
            m = R.search(l)
            if m: rmax = max(rmax, int(m.group(1)))
    print(f"{f.split('/')[-1]}\t{rmax}\t{' '.join(seq)}")

"""P6 の戻した行を別の台に渡す (highspy のない台で「戻した行あり」の MPS を作る)。

python rows_io.py out 土台.mps 戻した行を足した.mps 行.txt.gz     行だけを取り出す (highspy が要る)。1 行目に列の数と土台の sha256
python rows_io.py add 土台.mps 行.txt.gz 出力.mps                  土台 (ENOMOTO が書いた .o/.p) に足す (highspy は要らない)。土台の sha256 が違えば止まる
"""
import gzip, hashlib, sys
sha = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()


def out(fb, fp, fr):
    from pullback import read, row
    B, P = read(fb), read(fp); lp = P.getLp()
    with gzip.GzipFile(fr, 'wb', mtime=0) as h:
        h.write(f'{P.getNumCol()} {sha(fb)}\n'.encode())
        for i in range(B.getNumRow(), P.getNumRow()):
            ix, v = row(P, i); lo, up = float(lp.row_lower_[i]), float(lp.row_upper_[i])
            h.write((f'{lo!r} {up!r} ' + ' '.join(f'{int(j)}:{float(a)!r}' for j, a in zip(ix, v)) + '\n').encode())


def add(fb, fr, fo):
    L = gzip.open(fr, 'rt').read().splitlines(); n, h = L[0].split(); assert h == sha(fb), '土台が違う (版か前処理が違う)'
    col, kind, rhs, rng = {}, [], [], []
    for k, l in enumerate(L[1:]):
        t = l.split(); lo, up = float(t[0]), float(t[1]); r = f'p6_{k}'
        kd = 'E' if lo == up else 'G' if up == float('inf') else 'L'
        kind.append(f' {kd} {r}\n'); rhs.append(f' rhs {r} {(lo if kd == "G" else up)!r}\n')
        if kd == 'L' and lo != -float('inf'): rng.append(f' rng {r} {up - lo!r}\n')
        for e in t[2:]: j, a = e.split(':'); col.setdefault('c' + j, []).append(f' c{j} {r} {a}\n')
    sec, cur, o = '', None, []; seen = set()
    def flush():
        if cur is not None: o.extend(col.pop(cur, []))
    for l in open(fb):
        if not l[0].isspace():
            if sec == 'COLUMNS': flush(); cur = None; assert not col, ('土台にない列', list(col)[:3])
            if l.startswith('COLUMNS'): o.extend(kind)
            if sec == 'RHS': o.extend(rhs); rhs = []
            if sec == 'RANGES': o.extend(rng); rng = []
            w = l.split()[0]
            if rng and w in ('BOUNDS', 'ENDATA'): o.append('RANGES\n'); o.extend(rng); rng = []
            sec = w
        elif sec == 'COLUMNS':
            c = l.split()[0]
            if c != cur: flush(); cur = c
        o.append(l)
    assert not rhs and not rng, 'RHS の節がない'
    open(fo, 'w').writelines(o)


if __name__ == '__main__': {'out': out, 'add': add}[sys.argv[1]](*sys.argv[2:])

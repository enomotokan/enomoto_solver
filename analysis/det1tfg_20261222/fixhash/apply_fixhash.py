"""src の std の HashMap・HashSet を crate::fixhash の型 (種を固定した SipHash) に一括で差し替える (README の 8 節)。
使い方 (リポジトリの根で): python3 analysis/det1tfg_20261222/fixhash/apply_fixhash.py
- src/fixhash.rs を置き、src/lib.rs に `pub mod fixhash;` を足し、tests/ に std の型を弾くテストを置く。
- 何度かけても同じ結果になる。かけた後に cargo build --release で残りのエラー (新しく足された書き方) を手で直す。
"""
import re, pathlib, shutil
HERE = pathlib.Path(__file__).resolve().parent
root = pathlib.Path('.').resolve()
assert (root / 'src/lib.rs').exists(), 'リポジトリの根で実行する'
shutil.copy(HERE / 'fixhash.rs', root / 'src/fixhash.rs')
lib = (root / 'src/lib.rs').read_text()
if 'pub mod fixhash;' not in lib:
    lib = re.sub(r'(?m)^(mod cancel;)', 'pub mod fixhash;\n\\1', lib, count=1)
    assert 'pub mod fixhash;' in lib
    (root / 'src/lib.rs').write_text(lib)
shutil.copy(HERE / 'no_std_hash.rs', root / 'tests/no_std_hash.rs')

# 自前のハッシュ (IdentityU64Hasher) を使う所は std の型のまま残す
KEEP = re.compile(r'BuildHasherDefault<[A-Za-z:_]*IdentityU64Hasher>')
stats = {}
def cnt(k, n):
    stats[k] = stats.get(k, 0) + n

def fix_use(m):
    items = [x.strip() for x in m.group('body').split(',') if x.strip()]
    hs = [x for x in items if x in ('HashMap', 'HashSet')]
    rest = [x for x in items if x not in ('HashMap', 'HashSet')]
    out = []
    if rest:
        out.append('use std::collections::' + (rest[0] if len(rest) == 1 else '{' + ', '.join(rest) + '}') + ';')
    if hs:
        out.append('use crate::fixhash::' + (hs[0] if len(hs) == 1 else '{' + ', '.join(hs) + '}') + ';')
    cnt('use', 1)
    return m.group('ind') + ('\n' + m.group('ind')).join(out)

nfiles = 0
for p in sorted(root.glob('src/**/*.rs')):
    if p.name == 'fixhash.rs':
        continue
    s0 = p.read_text()
    lines = []
    for ln in s0.split('\n'):
        if KEEP.search(ln):
            # 自前のハッシュの行: 型も作り方も std のまま
            ln2 = re.sub(r'\b(?:crate::fixhash::)?(HashMap|HashSet)\b(?=<u64)', r'std::collections::\1', ln)
            ln2 = re.sub(r'= (?:crate::fixhash::)?(HashMap|HashSet)::', r'= std::collections::\1::', ln2)
            lines.append(ln2.replace('std::collections::std::collections::', 'std::collections::'))
            continue
        k0 = len(re.findall(r'std::collections::(?:HashMap|HashSet)\b', ln))
        ln = re.sub(r'std::collections::(HashMap|HashSet)\b', r'crate::fixhash::\1', ln); cnt('fullpath', k0)
        lines.append(ln)
    s = '\n'.join(lines)
    s = re.sub(r'(?m)^(?P<ind>[ \t]*)use crate::fixhash::\{?(?P<body>[^};]*)\}?;', lambda m: m.group(0), s)
    s = re.sub(r'(?m)^(?P<ind>[ \t]*)use std::collections::\{?(?P<body>[^};]*\b(?:HashMap|HashSet)\b[^};]*)\}?;', fix_use, s)
    # std の RandomState 専用の作り方を、BuildHasher が Default なら使える形に
    s, k = re.subn(r'\b(HashMap|HashSet)(::<[^()]*?>)?::new\(\)', r'\1\2::default()', s); cnt('new', k)
    s, k = re.subn(r'\b(HashMap|HashSet)::new\b(?!\()', r'\1::default', s); cnt('new_fn', k)
    s, k = re.subn(r'\b(HashMap|HashSet)(::<[^()]*?>)?::with_capacity\(((?:[^()]|\([^()]*\))*)\)', r'\1\2::with_capacity_and_hasher(\3, Default::default())', s); cnt('with_capacity', k)
    s, k = re.subn(r'\b(HashSet|HashMap)::from\(', r'\1::from_iter(', s); cnt('from', k)
    # 型の引数で BuildHasher を受ける関数 (hm_entries) は std の型のまま
    s = s.replace('m: &crate::fixhash::HashMap<K, V, S>', 'm: &std::collections::HashMap<K, V, S>')
    if s != s0:
        p.write_text(s); nfiles += 1
print('files', nfiles, stats)

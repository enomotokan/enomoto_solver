"""hsfast.md 11 節の切り分けの版を作る (コミットしない作業木で、リポジトリの根から python3 <この台本> を回す)。
src/mip/*.rs の `params.submip` の読み出しを `crate::mip::sg(params.submip, 番号)` に置き換え、番号と場所の表を sgmap.txt に書く。
src/mip/mod.rs の末尾に `sg` (環境変数 SG=a-b,c,... の番号の読み出しを偽 = 外側の扱いにする) を足す。"""
import re, glob
pat = re.compile(r'((?:[A-Za-z_]\w*\.)*[A-Za-z_]*params)\.submip\b(?!\s*:)')
idmap = []; nid = 0
for f in sorted(glob.glob('src/mip/*.rs')):
    s = open(f).read().split('\n'); ch = False
    for li, l in enumerate(s):
        code = l.split('//')[0] if '//' in l else l
        if 'params' not in code or '.submip' not in code:
            continue
        def rep(m):
            global nid
            nid += 1; idmap.append(f"{nid}\t{f}:{li + 1}")
            return f"crate::mip::sg({m.group(1)}.submip, {nid})"
        new = pat.sub(rep, code)
        if new != code:
            s[li] = new + l[len(code):]; ch = True
    if ch:
        open(f, 'w').write('\n'.join(s))
open('sgmap.txt', 'w').write('\n'.join(idmap) + '\n')
open('src/mip/mod.rs', 'a').write('''
pub(crate) fn sg(v: bool, id: u32) -> bool {
    if !v {
        return false;
    }
    static M: std::sync::OnceLock<Vec<(u32, u32)>> = std::sync::OnceLock::new();
    let m = M.get_or_init(|| {
        std::env::var("SG")
            .map(|s| {
                s.split(',')
                    .filter_map(|t| {
                        let mut it = t.split('-');
                        let a: u32 = it.next()?.trim().parse().ok()?;
                        let b: u32 = match it.next() { Some(x) => x.trim().parse().ok()?, None => a };
                        Some((a, b))
                    })
                    .collect()
            })
            .unwrap_or_default()
    });
    !m.iter().any(|&(a, b)| a <= id && id <= b)
}
''')
print(nid)

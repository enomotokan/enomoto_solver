"""前処理の内訳の集計: python3 ana.py <perf.data の置き場> <問題> ...
perf script の呼び出しの鎖から、外側の presolve_mip_depth の下にある見本だけを取り、
(1) presolve_mip_depth の直下の段 (閉包・iter などの汎用の枠は飛ばす) ごとの子を含む割合、
(2) その下の 2 段目、(3) 葉 (自身の時間) の上位を出す。割合は前処理の見本の数に対して。"""
import collections, re, subprocess, sys
from pathlib import Path
P = sorted(Path("/usr/lib/linux-tools").glob("*/perf"))[0]
SKIP = re.compile(r"(^|::)(call_once|call|call_mut|catch_unwind|try|do_call|scope|in_worker|spawn|with|__rust|iter|next|fold|for_each|map|collect|try_fold|spec_extend|from_iter|extend|pre_staged|stage|guard|run)$")
def short(s):
    # c++filt で戻した Rust の名前から、クレートの印 [..] と型引数を外し、最後の 2 つの段にする
    s = re.sub(r"\[[0-9a-f]+\]", "", s)
    while True:
        t = re.sub(r"<[^<>]*>", "", s)
        if t == s: break
        s = t
    parts = [x for x in s.split("::") if x and x not in ("_core", "mip", "{closure#0}", "{closure#1}", "{closure#2}")]
    return "::".join(parts[-2:]) if parts else s[:60]
def frames(path):
    out = subprocess.run(f"{P} script -i {path} -F ip,sym 2>/dev/null | c++filt", shell=True, capture_output=True, text=True).stdout
    st = []
    for l in out.splitlines():
        l = l.strip()
        if not l:
            if st: yield st
            st = []
        else:
            st.append(l.split(None, 1)[-1] if " " in l else "?")
    if st: yield st
D = Path(sys.argv[1])
for prob in sys.argv[2:]:
    tot = pre = 0; s1 = collections.Counter(); s2 = collections.Counter(); s3 = collections.Counter(); leaf = collections.Counter(); lcal = collections.Counter()
    for st in frames(D / f"pre_{prob}.data"):
        tot += 1
        idx = [i for i, s in enumerate(st) if "presolve_mip_depth" in s]
        if not idx: continue
        pre += 1
        below = []
        for s in reversed(st[: idx[-1]]):  # 根の側から。汎用の枠と、同じ名前の続き (閉包) は飛ばす
            k = short(s)
            if SKIP.search(k) or "presolve_mip_depth" in k or (below and below[-1] == k): continue
            below.append(k)
        a = below[0] if below else "(presolve_mip_depth 自身)"
        b = below[1] if len(below) > 1 else "-"
        c = below[2] if len(below) > 2 else "-"
        s1[a] += 1; s2[(a, b)] += 1; s3[(a, b, c)] += 1
        lf = re.sub(r"\[[0-9a-f]+\]", "", st[0]).replace("_core::", "").replace("mip::", "")
        leaf[lf[:110]] += 1
        # 葉を呼んだ当方の関数 (core・alloc・hashbrown・std を飛ばした最初の枠)
        cal = next((short(x) for x in st[1:] if not re.search(r"^(<)?(core|alloc|hashbrown|std)::|<(core|alloc|hashbrown|std)::|^<fixhash::DetState|\{closure", re.sub(r"\[[0-9a-f]+\]", "", x).replace("_core::", "").replace("mip::", "")) and not SKIP.search(short(x))), "?")
        lcal[(lf[:110], cal)] += 1
    print(f"== {prob}: 見本 {tot}、前処理 {pre} ({pre / 999:.2f} 秒相当)")
    for k, v in [kv for kv in s1.most_common(12) if kv[1] >= 0.005 * pre]:
        print(f"  {100 * v / pre:5.1f}%  {k}")
        for (a, b), w in s2.most_common():
            if a == k and w >= 0.02 * pre:
                print(f"           {100 * w / pre:5.1f}%  └ {b}")
                for (a2, b2, c2), u in s3.most_common():
                    if (a2, b2) == (a, b) and u >= 0.02 * pre: print(f"                    {100 * u / pre:5.1f}%  └ {c2}")
    print("  葉 (自身の時間):")
    for k, v in leaf.most_common(12):
        print(f"    {100 * v / pre:5.1f}%  {k}")
        for (a, b), w in lcal.most_common():
            if a == k and w >= 0.01 * pre: print(f"             {100 * w / pre:5.1f}%  ← {b}")

# WS の得と損の組を、既存のログの判定の行で机上で分ける (HEAD5 の依頼 2026-12-24、JCST。計測なし)
# 組ごとに、WS が最初の根で通した判定を、同じ場所 (同じ種類の判定の同じ順番) の既定の判定と並べ、
#   W だけ = go(w_WS, s_既定)、S だけ = go(w_既定, s_WS) を求める (go: w·s ≥ c、c は WS の行の値)。
# あわせて、既定の走で木の中の再スタート (再スタートの時のノード > 0) が起きたかを見る。
import json, gzip, re, os, sys, math
D = os.path.dirname(os.path.abspath(__file__))
PAT = re.compile(r"MIP: ROOTRESTART2 (cut round|heur resume check|end)\b.*?next stage ([\d.]+)s x shrink ([\d.]+) vs restart cost ([\d.]+)s.*-> restart (true|false)")
def scan(f):
    dec, k, tree_rst = [], 0, []
    for l in gzip.open(f, "rt", errors="replace"):
        m = PAT.match(l)
        if m: dec.append((k, m[1], float(m[2]), float(m[3]), float(m[4]), m[5] == "true")); continue
        m = re.match(r"MIP: restart (\d+): pseudocost observations: .*; nodes (\d+)", l)
        if m:
            k = int(m[1]); tree_rst.append(int(m[2]))
    return dec, tree_rst
def first_pass(dec):
    cnt = {}
    for k, tag, w, s, c, go in dec:
        if k != 0: break
        cnt[tag] = cnt.get(tag, 0) + 1
        if go: return tag, cnt[tag], w, s, c
    return None
def nth(dec, tag, n):
    i = 0
    for k, t, w, s, c, go in dec:
        if k == 0 and t == tag:
            i += 1
            if i == n: return w, s, c, go
    return None
CASES = [  # (名前, 既定の札, WS の札, スレッド, 問題, 種, 比 (記録から))
]
def pairs(def_tag, ws_tag, probs, seeds):
    for p in probs:
        for s in seeds:
            fd = os.path.join(D, "logs", f"{def_tag(s)}_{p}_s{s}_ours.log.gz"); fw = os.path.join(D, "logs", f"{ws_tag}_{p}_s{s}_ours.log.gz")
            if os.path.exists(fd) and os.path.exists(fw): yield p, s, fd, fw
go = lambda w, s, c: w > 0 and s > 0 and w * s >= c
def row(label, p, s, fd, fw):
    dd, td = scan(fd); dw, tw = scan(fw)
    fp = first_pass(dw)
    if not fp: return f"| {label} | {p} | {s} | (WS は最初の根で通さない) | — | — | — | {'あり' if any(n > 0 for n in td) else 'なし'} |"
    tag, n, ww, sw, c = fp
    b = nth(dd, tag, n)
    if not b: return f"| {label} | {p} | {s} | {tag} #{n} (既定に同じ場所なし) | — | — | — | {'あり' if any(n > 0 for n in td) else 'なし'} |"
    wd, sd, cd, gd = b
    wonly, sonly = go(ww, sd, c), go(wd, sw, c)
    return f"| {label} | {p} | {s} | {tag} #{n}: 既定 {'T' if gd else 'f'} | w {wd:.2f} → {ww:.2f}, s {sd:.3f} → {sw:.3f}, c {c:.2f} | {'T' if wonly else 'f'} | {'T' if sonly else 'f'} | {'あり (' + '・'.join(str(x) for x in td if x > 0) + ' ノード)' if any(x > 0 for x in td) else 'なし'} |"
print("| 集まり | 問題 | 種 | WS が最初に通した判定 | w・s (既定 → WS) | W だけで通る | S だけで通る | 既定の木の中の再スタート |\n|---|---|---|---|---|---|---|---|")
G13 = ["mushroom-best", "p200x1188c", "h80x6320d", "mik-250-20-75-4", "neos-3083819-nubu", "mc11", "neos-1456979", "neos-4413714-turia"]
for p, s, fd, fw in pairs(lambda s: "fx_def66_t1" if s == 1 else "fx_def_t1", "fx_WS_t1", G13, (1, 2, 3)):
    print(row("13 問 1T", p, s, fd, fw))
for p, s, fd, fw in pairs(lambda s: "p58_def_t1", "p58_WS_t1", ["dcmulti", "fiber", "h80x6320d", "mik-250-20-75-4", "neos-3083819-nubu", "nw04", "p200x1188c", "swath1"], (1,)):
    print(row("P58 1T", p, s, fd, fw))
for p, s, fd, fw in pairs(lambda s: "fx_def66_t4", "fx_WS_t4", G13, (1, 2, 3)):
    print(row("13 問 4T", p, s, fd, fw))
for p, s, fd, fw in pairs(lambda s: "p58_def_t4", "p58_WS_t4", ["beavma", "binkar10_1", "drayage-25-23", "h80x6320d", "mik-250-20-75-4", "neos-3083819-nubu", "nw04", "p200x1188c", "swath1"], (1,)):
    print(row("P58 4T", p, s, fd, fw))
for p, s, fd, fw in pairs(lambda s: "wsc_0_t1", "wsc_WS_t1", ["h80x6320d", "mik-250-20-75-4", "swath1"], (1, 2, 3, 4, 5)):
    print(row("9 節 1T", p, s, fd, fw))
for p, s, fd, fw in pairs(lambda s: "wsc_0_t4", "wsc_WS_t4", ["h80x6320d", "mik-250-20-75-4", "swath1"], (1, 2, 3, 4, 5)):
    print(row("9 節 4T", p, s, fd, fw))

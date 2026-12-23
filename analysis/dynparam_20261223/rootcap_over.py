"""ROOTCAP の 1 本の枠 (EACH) を超えて走った根の発見法を数える (HEAD5 の依頼 2026-12-23、Fnaw)。
python3 rootcap_over.py <ログ (gz) ...>
外側の `ROOTCAP h:` の行から次の `after root heuristics` までの `root heuristic X: found/none (S s)` で、S > 1.05 × EACH のものを
名前ごとに数える (回数・超えた秒の和・その回に解を出した数)。発見法の秒は 1 本ごとの壁時計。"""
import collections, gzip, re, sys
RX = re.compile(r"MIP: ROOTCAP h: root heuristics budget ([0-9.]+)s, ([0-9.]+)s each .*remaining ([0-9.]+)s, ([0-9.]+)s\)")
RH = re.compile(r"MIP: root heuristic (.+?): (found|none) \(([0-9.]+)s\)")
strip = lambda l: l.split("] ", 1)[1] if l.startswith("[") and "] " in l else l
agg = collections.defaultdict(lambda: [0, 0.0, 0, []]); runs = 0; calls = 0
for f in sys.argv[1:]:
    runs += 1; each = None
    for s in map(strip, gzip.open(f, "rt", errors="replace")):
        m = RX.match(s)
        if m: each = float(m.group(2)); calls += 1; continue
        if each is None: continue
        if s.startswith("MIP: after root heuristics"): each = None; continue
        h = RH.match(s)
        if h and float(h.group(3)) > 1.05 * each:
            a = agg[h.group(1)]; a[0] += 1; a[1] += float(h.group(3)) - each; a[2] += h.group(2) == "found"
            a[3].append(f"{f.split('/')[-1][:28]} {float(h.group(3)):.1f}/{each:.1f}{' found' if h.group(2) == 'found' else ''}")
print(f"ログ {runs}、ROOTCAP の行 {calls}")
for k, (n, ov, fd, ex) in sorted(agg.items(), key=lambda x: -x[1][1]):
    print(f"{k}: 超え {n} 回、超えた秒の和 {ov:.1f}、その回に解 {fd}; 例 {ex[:6]}")

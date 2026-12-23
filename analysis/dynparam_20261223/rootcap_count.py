"""ROOTCAP (根の発見法の枠) に当たる頻度を、既定のログから数える (候補 V、2026-12-23、Fnaw)。
python3 rootcap_count.py <ログ (gz) ...>
外側の求解の `MIP: ROOTCAP h: root heuristics budget TOT, EACH each (root LP .. weight W, remaining REM, T0)` の行と、その後の最初の
`MIP: after root heuristics: ... (T1)` の行を組にして、使った秒 T1 − T0 を全体の枠 TOT・残り REM と比べる (サブ MIP の中の行は
行頭の字下げで外す)。枠が残りより小さい (TOT < REM) ときだけ枠が効きうる。使った秒が枠の 9 割以上なら「届いた」と数える。"""
import gzip, re, sys
RX = re.compile(r"^(?:\[\s*[0-9.]+\] )?MIP: ROOTCAP h: root heuristics budget ([0-9.e+]+)s, ([0-9.e+]+)s each \(root LP ([0-9.]+)s(?: in ticks, weight ([0-9.]+))?, remaining ([0-9.]+)s, ([0-9.]+)s\)")
RA = re.compile(r"^(?:\[\s*[0-9.]+\] )?MIP: after root heuristics: .*\(([0-9.]+)s\)")
tot = {"logs": 0, "calls": 0, "binding": 0, "reached": 0}
rows = []
for f in sys.argv[1:]:
    tot["logs"] += 1
    cur = None
    for l in gzip.open(f, "rt", errors="replace"):
        m = RX.match(l)
        if m:
            cur = dict(tot=float(m.group(1)), each=float(m.group(2)), lp=float(m.group(3)), w=float(m.group(4) or 0), rem=float(m.group(5)), t0=float(m.group(6)))
            continue
        a = RA.match(l)
        if a and cur:
            used = float(a.group(1)) - cur["t0"]
            cur["used"] = used; tot["calls"] += 1
            b = cur["tot"] < cur["rem"]; r = b and used >= 0.9 * cur["tot"]
            tot["binding"] += b; tot["reached"] += r
            rows.append((f.split("/")[-1], cur["w"], cur["tot"], cur["rem"], used, b, r))
            cur = None
print(tot)
mx = sorted(rows, key=lambda x: -x[1])[:8]
print("重み w の大きい順:", [(n, round(w, 3), round(t, 1), round(rm, 1), round(u, 2)) for n, w, t, rm, u, b, r in mx])
print("枠が残りより小さい回:", [(n, round(w, 3), round(t, 1), round(u, 2), r) for n, w, t, rm, u, b, r in rows if b])
print("使った秒の最大:", sorted(((round(u, 2), n) for n, w, t, rm, u, b, r in rows), reverse=True)[:6])

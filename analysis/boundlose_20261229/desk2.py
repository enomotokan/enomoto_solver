"""机上 2: python3 desk2.py → desk2.md。木に入ってから根に戻る形 (既定の根のあと、木と根に残り時間を半分ずつ) で届きそうな下界の上限の見積もり。
根の続きの伸びは c30・c50 の走の (根のループの始めからの壁の秒, g) の線を読む。木の側は既定の終わりの g のままとみて、小さい方を取る (根と木の上乗せは数えない)。
戻る手間・足した行で木が遅くなる分・ALTROOT の停止の決まりは入っていないので、甘い見積もり。節点の LP 1 回の反復も並べる。"""
import gzip, json, re
from pathlib import Path
import split as S
from arms_lib import root_ours
D = Path(__file__).resolve().parent; R = {}
for l in open(D / "res5.jsonl"): r = json.loads(l); R[r["p"], r["q"], r["arm"]] = r
def itlp(p, q, a):
    m = re.findall(r"node diag: nodes (\d+) node LPs \d+ mean rows ([\d.]+) iters \d+ \(([\d.]+)/LP\)", gzip.open(D / f"logs/{p}_q{q}_{a}.log.gz", "rt", errors="replace").read())
    return f"{float(m[-1][2]):.0f}" if m else "-"
def curve(p, q, a): c = root_ours(p, q, a); return [(s - c[0][0], g) for s, g, _ in c]
o = ["| 問題 | スレッド | 並び | 既定 g | c30 g | 半分ずつの見積もり g (縮み) | 節点の LP の反復/回 既定→c30 | 解の g 既定→c30 |", "|---|---|---|---|---|---|---|---|"]
for t in ("1t600", "4t600"):
    for p in dict.fromkeys(k[0] for k in R):
        for q in (0, 1):
            d, c = R[p, q, "def_" + t], R[p, q, "c30_" + t]; a = root_ours(p, q, "def_" + t); L = a[-1][0] - a[0][0] + (600 - a[-1][0]) / 2
            gd, gc = S.g(p, d["bound"]), S.g(p, c["bound"]); e = min([gd] + [g for x in ("c30_", "c50_") for s, g in curve(p, q, x + t) if s <= L])
            sol = lambda r: "-" if r["objective"] in (None, "inf", "-inf") else f"{S.g(p, float(r['objective'])):.3g}"  # noqa: E731
            o.append(f"| {p} | {t} | {q} | {gd:.3g} | {gc:.3g} | {e:.3g} ({1 - e / gd:.0%}) | {itlp(p, q, 'def_' + t)}→{itlp(p, q, 'c30_' + t)} | {sol(d)}→{sol(c)} |")
(D / "desk2.md").write_text("\n".join(o) + "\n"); print("\n".join(o))

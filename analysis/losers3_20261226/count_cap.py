"""既存のログで、外側の根のサブ MIP が手間の上限 (6 秒) で止まった問題を数える: python3 count_cap.py > cap.tsv
対象は 2026-12-20 以降の記録のログ。最初の木の始まり (`TRSTAT: tree start`) より前の `sub-MIP:` の行 (外側のスレッドで解いたもの) のうち、
状態が TimeLimit で手間 (`TICKS cpu`) が 5.9 以上 8 未満の回を「上限で止まった」とする。残り時間が 86 秒より短くて上限が 6 秒を下回る回は数えない。
ログは札 (試作の切り替え) の違うものが混ざる。得になる数ではなく、止まり方の数"""
import collections, gzip, re, sys
from pathlib import Path
A = Path(__file__).resolve().parents[1]; names = sorted((p.stem for p in (A.parent / ".miplib_cache").glob("*.mps")), key=len, reverse=True)
C = {}; nl = 0
for d in sorted(A.glob("*2026122?")):
    for f in d.rglob("*.log.gz"):
        n = next((x for x in names if re.search(r"(^|[_.])" + re.escape(x) + r"($|[_.])", f.name[:-7])), None)
        if n is None: continue
        got = []; ours = False
        try:
            for l in gzip.open(f, "rt", errors="replace"):
                if "TRSTAT: tree start" in l: break
                if "  sub-MIP: " in l and (m := re.search(r"  sub-MIP: .*status (\w+), nodes (\d+), objective (\w+).*TICKS cpu (\S+)", l)):
                    got.append((m[1], int(m[2]), m[3] == "Some", float(m[4])))
        except Exception: pass
        if not got: continue
        nl += 1; t = re.search(r"[_.]t(\d+)([_.]|$)", f.name[:-7]); k = C.setdefault((n, t[1] if t else "?"), [0, 0, 0, 0, 0, []]); k[0] += 1
        cap = [g for g in got if g[0] == "TimeLimit" and 5.9 <= g[3] < 8]
        k[1] += bool(cap); k[2] += len(cap); k[3] += sum(g[1] == 0 for g in cap); k[4] += sum(g[2] for g in cap); k[5] += [g[1] for g in cap]
print("問題\tスレッド\tログ\t上限で止まったログ\t止まった回\tうち0ノード\tうち解あり\t止まったノード数の中央値")
for (n, t), k in sorted(C.items(), key=lambda x: (-x[1][1] / x[1][0], x[0])):
    if k[1]: print(n, t, *k[:5], sorted(k[5])[len(k[5]) // 2], sep="\t")
print("根のサブ MIP のあるログ", nl, "問題", len({n for n, _ in C}), "上限で止まった問題", len({n for (n, _), k in C.items() if k[1]}), file=sys.stderr)

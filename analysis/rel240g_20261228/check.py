"""届いた行を既知の答え (solu.json) と照合する: python check.py [--ref=枝の先端など]  (--ref があれば git show で読む。なければ手元の res_s*.jsonl・res_fix_s*.jsonl)
食い違い 1 件につき 1 行を出す。前に出したもの (<git dir>/rel240g_seen) は --new を付けると出さない。値は最小化の向き (240 問は全部最小化)。
- 下界が既知の最適値を越える / 解の値が既知の最適値より良い / 最適と言った値が最適値と違う / 実行可能解なしの判定が違う。
- 既知の最適値がない問題は、同じ問題のどれかの行の解の値 (両方のソルバー・両方の並びで一番良いもの) を下界が越えていないかを見る。
許容は 1e-6 の相対 (最適と言った値は、相対ギャップの分を足す)。"""
import collections, json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; REF = next((a[6:] for a in sys.argv if a.startswith("--ref=")), None); G = lambda *a: subprocess.run(["git", "-C", str(D), *a], capture_output=True, text=True).stdout  # noqa: E731
S = json.loads((D / "solu.json").read_text()); names = [f"res_{f}s{k}.jsonl" for f in ("", "fix_") for k in range(8)] + [f"res_{f}s{k}m.jsonl" for f in ("", "fix_") for k in range(8)]; R = []
for n in names:
    t = G("show", f"{REF}:./{n}") if REF else ((D / n).read_text() if (D / n).exists() else "")
    for i, l in enumerate(t.splitlines()):
        try: r = json.loads(l)
        except ValueError: print("読めない行", n, i + 1); continue
        R.append((n, r))
best = collections.defaultdict(lambda: float("inf"))
for _, r in R:
    if r.get("objective") is not None: best[r["problem"]] = min(best[r["problem"]], r["objective"])
SEEN = Path(G("rev-parse", "--absolute-git-dir").strip()) / "rel240g_seen"; seen = set(SEEN.read_text().splitlines()) if "--new" in sys.argv and SEEN.exists() else set(); out = []
for n, r in R:
    p, o, b, st, s = r["problem"], r.get("objective"), r.get("bound"), r["status"], S.get(r["problem"]); e = lambda v: 1e-6 * max(1.0, abs(v)); w = []  # noqa: E731
    if s and s["kind"] == "inf":
        if o is not None or st == "optimal": w.append(f"解なしの問題に解 {o}")
    elif s and s["kind"] == "opt":
        v = s["value"]
        if st == "infeasible": w.append(f"解のある問題 (最適値 {v}) を解なしと答えた")
        else:
            if b is not None and b > v + e(v): w.append(f"下界 {b} が最適値 {v} を越えた")
            if o is not None and o < v - e(v): w.append(f"解 {o} が最適値 {v} より良い")
            if st == "optimal" and o is not None and o > v + e(v) + 1.01 * r["gap"] * max(1.0, abs(v), abs(o)): w.append(f"最適と答えた値 {o} が最適値 {v} と違う")
    else:
        m = best[p]
        if st == "infeasible" and m < float("inf"): w.append(f"別の行に解 {m} があるのに解なしと答えた")
        elif b is not None and m < float("inf") and b > m + e(m): w.append(f"下界 {b} が別の行の解 {m} を越えた")
    for x in w:
        t = f"{p} {r['th']}T perm{r['perm']} {r['solver']} gap{r['gap']:g} {st} {r['ver']} ({n}, {r['at']}): {x}"
        if t not in seen: out.append(t)
for t in out: print(t)
if "--new" in sys.argv: open(SEEN, "a").write("".join(t + "\n" for t in out))
print(f"# {len(R)} 行を照合、{'新しい' if '--new' in sys.argv else ''}食い違い {len(out)} 件、既知の答えのない問題 {len({r['problem'] for _, r in R if r['problem'] not in S or S[r['problem']]['kind'] not in ('opt', 'inf')})} 問", file=sys.stderr)

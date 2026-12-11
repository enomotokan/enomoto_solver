"""res.jsonl を集計して summ.txt に書く: python analysis/cpsatpre_20261202/summ.py > analysis/cpsatpre_20261202/summ.txt
- 比べる量: 列 (当方: 前処理後の自由な列 / CP-SAT: ログの PresolvedNumVariables)、非零 (当方: 非零 / CP-SAT: ログの PresolvedNumTerms)。
  行は表し方が違う (CP-SAT は節・含意・ExactlyOne などに分ける) ので参考に出すだけ。
- CP-SAT の前処理は MPModel から移すときの glop の LP 前処理 (glop 段) と、CP-SAT 自身の前処理 (CP 段) の 2 段。
- 比べから外す: CP-SAT が前処理で止まらなかった問題 (INFEASIBLE と誤る 11 問・MODEL_INVALID 10 問。段階 1 の README の通り、
  連続変数を整数に倍率をかけて置き換える近似のせい)。当方は根の LP の前の最後の `presolve: rows` の行 (使わなかった
  「presolve again」は除く)。
- 比 = (CP-SAT + 1) / (当方 + 1) (前処理で解けて 0 列の問題があるため 1 を足す)。比 < 1 は CP-SAT の方が小さい。どの比も閾値として求解に入れない (並べ替えと分け方にだけ使う)。"""
import json, math
from collections import Counter, defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
K = json.loads((D.parents[0] / "cpsat_20261202/kinds.json").read_text())
R = [json.loads(l) for l in (D / "res.jsonl").read_text().splitlines() if l.strip()]
# 段階 1 (analysis/cpsat_20261202) で CP-SAT が既知の値と食い違った問題 (実行不能と誤る・最適値が違う) は、MPModel から移した
# CP-SAT のモデルが元の問題と同じでない (連続変数の整数への置き換えと係数の近似のせい) ので、前処理の量も比べから外す
WT = D.parents[1]
SOLU = json.loads((WT / "analysis/combo2_20261125/s2/solu.json").read_text())
SOLU.update({k: v for k, v in json.loads((WT / "analysis/bighighs_20261201/c/pw/solu.json").read_text()).items() if k not in SOLU})
BAD = set()
for f in sorted((WT / "analysis/cpsat_20261202").glob("res_*.jsonl")):
    for l in f.read_text().splitlines():
        r = json.loads(l)
        if r.get("solver") != "cpsat":
            continue
        x, sv = r["result"], SOLU.get(r["problem"])
        if x.get("status") == "infeasible":
            BAD.add(r["problem"])
        elif x.get("status") == "optimal" and isinstance(sv, dict) and sv.get("kind") == "opt" and abs(x["objective"] - sv["value"]) > 1e-6 * max(1, abs(sv["value"])):
            BAD.add(r["problem"])
# 仕組みごとの rule のまとめ (rule の名の頭で分ける。回数は当てはめた数で、消えた列の数ではない)
MECH = [("双対の固定・支配", ("dual: fix", "domination: fixed", "dual: reduced domain", "domination: in at most one", "domination: in exactly one", "domination: dual", "dual: enforced", "dual: make encoding", "dual: equivalence", "dual: only one", "dual: remove")),
        ("2 変数の等式の代入 (affine)", ("affine:", "linear: remapped using affine")),
        ("重複した行・列", ("duplicate:", "linear: fixed or dup", "duplicate column")),
        ("プロービング", ("probing:",)),
        ("対称性", ("symmetry:",)),
        ("使わない変数の消去", ("presolve: ", "unused")),
        ("行の支配・包含 (setppc・at_most_one)", ("setppc:", "at_most_one:", "exactly_one:")),
        ("論理の制約への言い換え (Gm3w の受け持ち)", ("bool_or:", "bool_and:", "linear2: convert", "linear: extracted enforcement", "linear: positive", "linear: negative", "linear: small Boolean", "incompatible linear")),
        ("共通部分のくくり出し (JhRi の受け持ち)", ("linear matrix:",))]


def mech_of(k):
    if k.startswith("TODO") or "iteration" in k:
        return None
    for name, keys in MECH:
        if any(k.startswith(x) or x in k for x in keys):
            return name
    return "そのほか"


def ours_final(o):
    ps = o.get("presolve") or []
    if not ps:
        return None
    ag = o.get("again") or []
    last = ps[-1]
    if ag and ag[-1][2] == "not used" and len(ps) >= 2:
        last = ps[-2]
    return {"m": last[1], "n": last[3], "nnz": last[5], "m0": ps[0][0], "n0": ps[0][2], "nnz0": ps[0][4]}


rows = []
for r in R:
    c, o = r["cpsat"], r["ours"]
    of = ours_final(o)
    if c.get("PresolvedNumVariables") is None or of is None or not c.get("mps") or r["problem"] in BAD:
        continue
    fx = (o.get("probing") or [0, 0, 0, 0, 0])[2] + o.get("domfix", 0) * (0 if o.get("domfix_dropped") else 1)
    rows.append(dict(p=r["problem"], kind=K[r["problem"]]["kind"], m0=c["mps"][0], n0=c["mps"][1], z0=c["mps"][2],
                     gm=c["glop"][0] if c.get("glop") else None, gn=c["glop"][1] if c.get("glop") else None, gz=c["glop"][2] if c.get("glop") else None,
                     cn=c["PresolvedNumVariables"], cm=c["PresolvedNumConstraints"], cz=c["PresolvedNumTerms"], on=of["n"], om=of["m"], oz=of["nnz"],
                     rules=c["rules"], stages=c["stages"], cw=c["wall"], ow=o.get("t_root"), ofix=fx, aff=c.get("affine") or 0,
                     sym=c.get("symmetry") or [], osym=o.get("symmetry") or []))

print(f"比べた問題 {len(rows)} (res.jsonl {len(R)} 問のうち CP-SAT が前処理で止まり、当方の前処理の行が取れ、段階 1 で CP-SAT が食い違わなかったもの)")
print(f"外した食い違いの問題 {len(BAD)}: {', '.join(sorted(BAD))}\n")
gm = lambda xs: math.exp(sum(math.log(max(x, 1e-9)) for x in xs) / len(xs)) if xs else float("nan")
for kind in ("all", "bin", "int", "mixed"):
    sub = [x for x in rows if kind == "all" or x["kind"] == kind]
    # 0 列 (前処理で解けた) があるので、どの比も 1 を足してから取る
    rn = [(x["cn"] + 1) / (x["on"] + 1) for x in sub]; rz = [(x["cz"] + 1) / (x["oz"] + 1) for x in sub]
    gn = [(x["gn"] + 1) / (x["n0"] + 1) for x in sub if x["gn"] is not None]; on = [(x["on"] + 1) / (x["n0"] + 1) for x in sub]; cn = [(x["cn"] + 1) / (x["n0"] + 1) for x in sub]
    print(f"{kind:5s} {len(sub):3d} 問: 列の比 (CP-SAT/当方) の幾何平均 {gm(rn):.3f}、CP-SAT が 0.9 倍未満 {sum(v < 0.9 for v in rn)} 問・1.1 倍超 {sum(v > 1.1 for v in rn)} 問 | "
          f"非零の比 {gm(rz):.3f} | 元からの列の残り: glop 段 {gm(gn):.3f}・CP-SAT {gm(cn):.3f}・当方 {gm(on):.3f}")
print("\n## CP-SAT の方が列を大きく減らす問題 (列の比の小さい順、上位 40)\n")
print(f"{'問題':28s} {'型':5s} {'元の列':>7s} {'glop':>7s} {'CP-SAT':>7s} {'当方':>7s} {'比':>5s} | {'元の非零':>8s} {'CP項':>8s} {'当方非零':>8s} | 目立つ rule (回数)")
KEY = ("domination", "dual", "duplicate", "probing", "variables: detect", "affine", "presolve: ", "symmetry", "at_most_one", "setppc", "bool_or", "linear: ", "deductions")
for x in sorted(rows, key=lambda x: (x["cn"] + 1) / (x["on"] + 1))[:40]:
    top = sorted(((v, k) for k, v in x["rules"].items() if not k.startswith("TODO") and "iteration" not in k), reverse=True)[:5]
    print(f"{x['p'][:28]:28s} {x['kind']:5s} {x['n0']:7d} {x['gn'] or 0:7d} {x['cn']:7d} {x['on']:7d} {x['cn']/max(x['on'],1):5.2f} | {x['z0']:8d} {x['cz']:8d} {x['oz']:8d} | " + "; ".join(f"{k[:46]} ({v})" for v, k in top))
print("\n## 当方の方が列を大きく減らす問題 (比の大きい順、上位 15)\n")
for x in sorted(rows, key=lambda x: -(x["cn"] + 1) / (x["on"] + 1))[:15]:
    print(f"{x['p'][:28]:28s} {x['kind']:5s} {x['n0']:7d} {x['gn'] or 0:7d} {x['cn']:7d} {x['on']:7d} {x['cn']/max(x['on'],1):5.2f}")

print("\n## rule ごと: 効いた問題の数・回数の和 (TODO の rule は効いていない候補の数え)。「小」= 列の比 < 0.9 の問題の中での数\n")
small = {x["p"] for x in rows if (x["cn"] + 1) / (x["on"] + 1) < 0.9}
cnt, tot, cs = Counter(), Counter(), Counter()
for x in rows:
    for k, v in x["rules"].items():
        cnt[k] += 1; tot[k] += v
        if x["p"] in small:
            cs[k] += 1
for k, n in sorted(cnt.items(), key=lambda t: (-t[1], t[0])):
    if n >= 5:
        print(f"{n:4d} 問 (小 {cs[k]:3d}/{len(small)}) 回数 {tot[k]:>12,d}  {k}")
print("\n## 仕組みごと: 当てはめた問題の数 (全部 / 列の比 < 0.9 の問題) と回数の和\n")
mp, ms, mt = Counter(), Counter(), Counter()
for x in rows:
    seen = set()
    for k, v in x["rules"].items():
        mm = mech_of(k)
        if mm:
            mt[mm] += v; seen.add(mm)
    for mm in seen:
        mp[mm] += 1; ms[mm] += x["p"] in small
for name in [n for n, _ in MECH] + ["そのほか"]:
    print(f"{name:40s} {mp[name]:4d} 問 / 小 {ms[name]:3d} 問 (小は {len(small)} 問) 回数 {mt[name]:>12,d}")
print("\n## 段ごと: 回った問題・数えの和・秒の和\n")
st = defaultdict(Counter); sp = Counter(); ssec = Counter()
for x in rows:
    for k, v in x["stages"].items():
        sp[k] += 1; ssec[k] += v.get("secs", 0)
        for kk, vv in v.items():
            if kk not in ("calls", "secs"):
                st[k][kk] += vv
for k, n in sorted(sp.items(), key=lambda t: -ssec[t[0]]):
    print(f"{k:45s} {n:4d} 問 {ssec[k]:9.1f} 秒  " + ", ".join(f"{kk}={vv:,d}" for kk, vv in st[k].most_common(4)))
print("\n## 対称性 (CP-SAT のログの [Symmetry] 行のある問題)\n")
for x in rows:
    s = [l for l in x["sym"] if "orbit" in l.lower() or "generator" in l.lower() or "fix" in l.lower()]
    if s:
        print(f"{x['p'][:28]:28s} CP-SAT: {' | '.join(l[:110] for l in s[:3])}  当方: {(x['osym'] or [''])[-1][:80]}")

# 仕組みごとに、CP-SAT の数え (ログの段・rule) と当方の数え (ログ) を並べる。数えの意味は両者で少し違う (下の各行の注)
print("\n## 仕組みごとの CP-SAT と当方の数え (比べた問題で。「CP>当」= CP-SAT の数えが当方より大きい問題の数)\n")
OURS = {json.loads(l)["problem"]: json.loads(l)["ours"] for l in (D / "res.jsonl").read_text().splitlines() if l.strip()}
rule = lambda x, *ks: sum(v for k, v in x["rules"].items() if any(k.startswith(kk) for kk in ks))
stg = lambda x, s, k: x["stages"].get(s, {}).get(k, 0)
items = [
    ("プロービングで固定した 0-1 (CP: Probe の fixed_bools / 当: probing の fixed の和)", lambda x: stg(x, "Probe", "fixed_bools"), lambda o: o.get("probe_fixed_sum", 0)),
    ("プロービングで見つけた同値 (CP: Probe の equiv / 当: equivalent binary pairs)", lambda x: stg(x, "Probe", "equiv"), lambda o: o.get("equiv", 0)),
    ("変数どうしの支配で固定 (CP: domination: fixed to lb/ub / 当: dominated binaries、閾値 ENOMOTO_T_MIP_DOMCOL_MIN_FRAC で捨てた分は 0)",
     lambda x: rule(x, "domination: fixed to"), lambda o: 0 if o.get("domfix_dropped") else o.get("domfix", 0)),
    ("同じ、当方の捨てた分も数える (当: 見つけた dominated binaries の和)", lambda x: rule(x, "domination: fixed to"), lambda o: o.get("domfix", 0)),
    ("双対の固定 (CP のみ: dual: fix variable。ロックの数による固定を含み、当方の dualfix はログに出ないので比べられない)", lambda x: rule(x, "dual: fix variable"), lambda o: 0),
    ("支配で足した含意・at most one の中の支配 (CP のみ: domination: added implications / in at most one / in exactly one)", lambda x: rule(x, "domination: added implications", "domination: in at most one", "domination: in exactly one"), lambda o: 0),
    ("重複した列 (CP: DetectDuplicateColumns の num_removed_vars / 当: parallel columns merged)", lambda x: stg(x, "DetectDuplicateColumns", "num_removed_vars"), lambda o: o.get("parcols", 0)),
    ("重複した行 (CP: duplicate: removed constraint / 当: merged parallel rows)", lambda x: rule(x, "duplicate: removed constraint"), lambda o: o.get("parrows", 0)),
    ("右辺の違う重複行を 1 本にまとめる (CP のみ: duplicate: merged rhs)", lambda x: rule(x, "duplicate: merged rhs"), lambda o: 0),
    ("1 列だけ違う行の組から 0-1 の同値 (CP のみ: dual: equivalent Boolean in near-duplicate constraints)", lambda x: rule(x, "dual: equivalent Boolean in near-duplicate"), lambda o: 0),
    ("対称性で固定 (CP のみ: symmetry: fixed to false ...)", lambda x: rule(x, "symmetry: fixed"), lambda o: 0),
]
for name, fc, fo in items:
    a = [(x["p"], fc(x), fo(OURS[x["p"]])) for x in rows]
    gt = [t for t in a if t[1] > t[2]]
    print(f"- {name}\n    CP-SAT が働いた {sum(t[1] > 0 for t in a)} 問 (和 {sum(t[1] for t in a):,d})、当方が働いた {sum(t[2] > 0 for t in a)} 問 (和 {sum(t[2] for t in a):,d})、CP>当 {len(gt)} 問: "
          + ", ".join(f"{p} {c}/{o}" for p, c, o in sorted(gt, key=lambda t: -(t[1] - t[2]))[:12]))
pv = [(x["p"], stg(x, "Probe", "probed"), OURS[x["p"]].get("probe_first")) for x in rows]
lim = [(p, c, o) for p, c, o in pv if o and o[0] < o[1]]
print(f"\n- プロービングの量: 当方の最初のプロービングが 0-1 列の一部しか調べなかった問題 {len(lim)} 問 (調べた/0-1 列、CP-SAT の probed は全段の和): "
      + ", ".join(f"{p} {o[0]}/{o[1]} (CP {c:,d})" for p, c, o in sorted(lim, key=lambda t: t[2][0] / max(t[2][1], 1))[:20]))

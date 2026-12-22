"""q4 の集計: res_q4.jsonl と logs/q4 → q4.md。HiGHS の前処理の秒は gapsplit (analysis/gapsplit_20261221/logs/<問題>_highs.log.gz) から。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; G = D.parents[0] / "gapsplit_20261221" / "logs"
rows = [json.loads(l) for l in open(D / "res_q4.jsonl")]
def hpre(p):
    f = G / f"{p}_highs.log.gz"
    if not f.exists(): return None
    m = re.search(r"^\s*([0-9.]+) \(Presolve\)", gzip.open(f, "rt").read(), re.M)
    return float(m[1]) if m else None
out = []
for r in rows:
    p = r["problem"]; err = gzip.open(D / "logs/q4" / f"{p}.log.gz", "rt").read()
    passes = re.findall(r"PRELCG P pass \d+: probed (\d+) of (\d+) \(([0-9.]+)s.*?propagation ([0-9.]+)s.*?enumeration ([0-9.]+)s", err)
    calls = len(re.findall(r"PRELCG P engine built", err))
    st = r.get("st", {})
    P = sum(v for k, v in st.items() if k.startswith("probe@re"))  # PRETIME の probe@re (P を含む前処理のプロービングの段)
    pt = sum(float(x[2]) for x in passes)
    enum = sum(float(x[4]) for x in passes)  # 巡ごとの「so far」は呼び出しの中の累計なので、呼び出しの最後の巡だけ足す
    # 呼び出しごとに最後の巡の累計を取る
    enum = 0.0; prop = 0.0; last = None
    for m in re.finditer(r"PRELCG P engine built|PRELCG P pass \d+: .*?propagation ([0-9.]+)s.*?enumeration ([0-9.]+)s", err):
        if m[0].startswith("PRELCG P engine"):
            if last: prop += last[0]; enum += last[1]
            last = None
        else: last = (float(m[1]), float(m[2]))
    if last: prop += last[0]; enum += last[1]
    capped = sum(1 for x in passes if int(x[0]) < int(x[1]))
    out.append(dict(p=p, pre=r.get("pretime"), P=pt, calls=calls, passes=len(passes), capped=capped, enum=enum, prop=prop,
                    sym=st.get("sym", 0.0), rep=sum(r.get("reprobe", [])), det=(r.get("sym_line") or (0, 0))[1], hp=hpre(p), stopped=r["stopped"]))
out.sort(key=lambda e: -(e["pre"] or 0))
L = ["| 問題 | 前処理 | P (呼び出し/巡/上限で止まった巡) | うち列挙 | うち列の探りの伝播 | 対称性の段 | うち検出 | うち ORBPP_REPROBE | HiGHS の前処理 |", "|---|---|---|---|---|---|---|---|---|"]
for e in out:
    if (e["pre"] or 0) < 3.0: continue
    L.append(f"| {e['p']} | {e['pre']:.1f} | {e['P']:.1f} ({e['calls']}/{e['passes']}/{e['capped']}) | {e['enum']:.1f} | {e['prop']:.1f} | {e['sym']:.1f} | {e['det']:.1f} | {e['rep']:.1f} | {'' if e['hp'] is None else f'{e[chr(104)+chr(112)]:.1f}'} |")
n = len(out)
def cnt(f): return sum(1 for e in out if f(e))
S = [f"- 124 問のうち前処理 (PRETIME) が 3 秒以上: {cnt(lambda e:(e['pre'] or 0)>=3)} 問、10 秒以上: {cnt(lambda e:(e['pre'] or 0)>=10)} 問、30 秒以上: {cnt(lambda e:(e['pre'] or 0)>=30)} 問。",
     f"- PRELCG `P` が 5 秒以上: {cnt(lambda e:e['P']>=5)} 問 (うち上限で止まった巡がある {cnt(lambda e:e['P']>=5 and e['capped']>0)} 問)、10 秒以上: {cnt(lambda e:e['P']>=10)} 問。`P` の合計 {sum(e['P'] for e in out):.0f} 秒、前処理の合計 {sum((e['pre'] or 0) for e in out):.0f} 秒。",
     f"- `P` の中の列挙が 2 秒以上: {cnt(lambda e:e['enum']>=2)} 問 (合計 {sum(e['enum'] for e in out):.0f} 秒)。列の探りの伝播が 2 秒以上: {cnt(lambda e:e['prop']>=2)} 問 (合計 {sum(e['prop'] for e in out):.0f} 秒)。",
     f"- 対称性の段が 2 秒以上: {cnt(lambda e:e['sym']>=2)} 問 (合計 {sum(e['sym'] for e in out):.0f} 秒)。うち ORBPP_REPROBE が回った問題 {cnt(lambda e:e['rep']>0)} 問 (合計 {sum(e['rep'] for e in out):.1f} 秒)、検出 (detect) の合計 {sum(e['det'] for e in out):.1f} 秒。",
     f"- 前処理が HiGHS の前処理の 3 倍以上かつ 5 秒以上長い: {cnt(lambda e:e['hp'] is not None and (e['pre'] or 0)>=3*e['hp'] and (e['pre'] or 0)-e['hp']>=5)} 問 ({', '.join(e['p'] for e in out if e['hp'] is not None and (e['pre'] or 0)>=3*e['hp'] and (e['pre'] or 0)-e['hp']>=5)})。",
     f"- 外から止めた (660 秒): {cnt(lambda e:e['stopped'])} 問。"]
open(D / "q4.md", "w").write("# q4 の集計 (q4sum.py)\n\n" + "\n".join(S) + "\n\n前処理 3 秒以上の問題 (秒):\n\n" + "\n".join(L) + "\n")
print("\n".join(S)); print("\n".join(L))

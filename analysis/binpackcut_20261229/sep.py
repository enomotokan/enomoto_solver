"""分離と下界の集計: python3 sep.py 置き場... 。縮み = (足した後 − 根のループの後) ÷ (既知の最適値 − 根のループの後)。値は最小化の形"""
import json, re, sys
from pathlib import Path
import run_opt
D = Path(__file__).resolve().parent; P = json.loads((D / "problems.json").read_text()); N = list(dict.fromkeys(P["named"] + P["all"]))
def read(f):
    s = f.read_text(); r = {}
    m = re.search(r'"status": "([^"]+)"', s); r["st"] = m and m[1]
    m = re.search(r"PACKCUT: root loop end obj (\S+) ok (\w+) restarts (\d+) at ([\d.]+)", s); r["root"] = m and (float(m[1]), m[2], float(m[4]))
    q = []
    for l in s.splitlines():
        m = re.match(r"PACKCUT: sep (\d+) time ([\d.]+) bins M (\d+) D (\d+) D>M (\d+) Dnc>M (\d+) K (\d+) K>M (\d+) K>MD (\d+) agg (\d+) clq (\d+) eff (\S+) (\S+) (\S+) (\S+) kstat KStat \{ tried: (\d+), inside: (\d+), fail: (\d+), unlifted: (\d+)", l)
        if m: q.append(dict(zip("i t M D DM DN K KM KD G C eM eD eN eK tried inside fail unl".split(), map(float, m.groups()))) | {"stop": "STOPPED" in l})
    r["sep"] = q; r["bad"] = max((int(m[1]) for m in re.finditer(r"outside 0 cut off by (\d+) of", s)), default=0)
    m = re.search(r"PACKCUT: end obj (\S+) -> (\S+) rounds (\d+) sep ([\d.]+) lp ([\d.]+) total ([\d.]+)", s); r["end"] = m and tuple(map(float, m.groups()))
    return r
def gain(n, r):
    if not r["end"]: return None
    a, b = r["end"][:2]; o = run_opt.opt(n)
    return None if o is None or o - a <= 1e-6 * max(1, abs(o)) else (b - a) / (o - a)
if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(f"## {d}\n| 問題 | 根のループの後 | 足した後 | 最適値 | 縮み | M | D | D>M | うちクリークの形でない | K | K>M | K>M・D | K の外せず | G | C | 最大の効き目 M / D / K | ラウンド | 秒 |\n|" + "---|" * 18); other = []; k5 = 0
        for n in N:
            f = D / d / f"{n}.txt"
            if not f.exists(): continue
            r = read(f)
            if not r["end"] or not r["sep"]: other.append(f"{n} ({r['st']}{'' if not r['root'] else ' ok=' + r['root'][1]})"); continue
            s = r["sep"][0]; g = gain(n, r); i = lambda k: f"{s[k]:g}"; k5 += g is not None and g >= .05
            print(f"| {n} | {r['end'][0]:.8g} | {r['end'][1]:.8g} | {run_opt.opt(n)} | {'—' if g is None else f'{100 * g:.2f}%'} | {i('M')} | {i('D')} | {i('DM')} | {i('DN')} | {i('K')} | {i('KM')} | {i('KD')} | {i('fail')} | {i('G')} | {i('C')} | {s['eM']:.1e} / {s['eD']:.1e} / {s['eK']:.1e} | {r['end'][2]:g}{' 打切' if any(q['stop'] for q in r['sep']) else ''} | {r['end'][5]:.1f} |{' 暫定解を切った ' + str(r['bad']) if r['bad'] else ''}")
        print(f"\n5% 以上縮んだ {k5}。根の後まで着かない: {', '.join(other)}\n")

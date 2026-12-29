"""分離と下界の集計: python3 sep.py 置き場... 。伸び = (RLT の後 − 根のループの後) ÷ (既知の最適値 − 根のループの後)"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; P = json.loads((D / "problems.json").read_text())
S = {k: v.get("value") for k, v in json.loads((D.parent / "rel240c_20261204/solu.json").read_text()).items()}
for l in (D.parents[1] / "scripts/miplib2017-v31.solu").read_text().splitlines():
    t = l.split()
    if len(t) == 3 and t[0] in ("=opt=", "=best=") and S.get(t[1]) is None: S[t[1]] = float(t[2])
def read(f):
    s = f.read_text(); r = dict(st=re.search(r'"status": "([^"]+)"', s)); r["st"] = r["st"] and r["st"][1]
    m = re.search(r"RLT: root loop end obj (\S+) ok (\w+) restarts (\d+) at ([\d.]+)", s); r["root"] = m and (float(m[1]), m[2], int(m[3]), float(m[4]))
    m = re.search(r"RLT: detect .*? time ([\d.]+)", s); r["det"] = m and float(m[1])
    r["sep"] = [dict(t=float(a[1]), viol=int(a[2]), mult=int(a[3]), ev=int(a[4]), n=[int(a[i]) for i in (5, 6, 7, 8)], n2=[int(a[i]) for i in (9, 10, 11, 12)], eff2=[float(v) for v in a[13].split()], eff=[float(v) for v in a[14].split()], sel=int(a[15]), stop="STOPPED" in a[0])
                for a in re.finditer(r"RLT: sep \d+ time ([\d.]+) viol_prod (\d+) mults (\d+) evals (\d+) direct (\d+) full (\d+) mixtight (\d+) mix (\d+) clq_only \d+ two (\d+)/(\d+)/(\d+)/(\d+) eff2 (.*?) eff (.*?) cuts .*? selected (\d+).*", s)]
    m = re.search(r"RLT: end obj (\S+) -> (\S+) rounds (\d+) sep ([\d.]+) lp ([\d.]+) total ([\d.]+)", s); r["end"] = m and (float(m[1]), float(m[2]), int(m[3]), float(m[4]), float(m[5]), float(m[6]))
    return r
if __name__ == "__main__":
    for d in sys.argv[1:]:
        print(f"## {d}\n| 問題 | 根のループの後 | RLT の後 | 最適値 | 伸び ÷ 残り | 破れた積 | 掛けない式 | (a) 全項・片側 | (b) 全項・両側あり | (c) 緩い式あり (損なし/損あり) | 最大の効き目 | ラウンド | 検出 | 分離 1 回目 | 分離計 | LP 計 |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        nv = ne = nt = 0; other = []
        for n in P["all"]:
            f = D / d / f"{n}.txt"
            if not f.exists(): continue
            r = read(f)
            if not r["end"]: other.append(f"{n}({r['st']}{'' if not r['root'] else ' 根 ok=' + r['root'][1]})"); continue
            nt += 1; a, b, k, ts, tl, _ = r["end"]; o = S.get(n); s0 = r["sep"][0]; g = None
            # 最小化の形の値は、最大化の問題では符号が逆
            if o is not None:
                if a > o + 1e-6 * max(1, abs(o)) and -a <= o + 1e-6 * max(1, abs(o)) or (a > o and abs(a + o) < abs(a - o)): o = -o
                g = (b - a) / (o - a) if o - a > 1e-6 * max(1, abs(o)) else None
            nv += sum(s0["n"]) > 0; ne += g is not None and g >= .05
            print(f"| {'**' * (n in P['hard'])}{n}{'**' * (n in P['hard'])} | {a:.8g} | {b:.8g} | {o} | {'—' if g is None else f'{100 * g:.2f}%'} | {s0['viol']} | {s0['n'][0]} | {s0['n'][1] - s0['n2'][1]} | {s0['n2'][1]} | {s0['n'][2]}/{s0['n'][3]} | {max(s0['eff']):.1e} | {k} | {r['det']:.2f} | {s0['t']:.2f} | {ts:.1f} | {tl:.1f} |")
        print(f"\n根の後まで着いた {nt}、破れた式あり {nv}、効いた (5% 以上) {ne}。着かない: {', '.join(other)}\n")

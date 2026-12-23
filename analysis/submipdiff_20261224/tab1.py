"""段 1 の表: 問題ごとに、双方のサブ MIP の一覧 (固定の数・打ち切り値・ノード・値・時刻)。python3 tab1.py [問題,...]
HiGHS は SUBDIAG の行、当方は `sub-MIP dump` と、それに続く `sub-MIP:` の行 (外側の根だけ書き出すので、木の中のサブ MIP は入らない)。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent


def highs(p):
    st, out = {}, []
    for l in gzip.open(D / f"logs1/{p}_highs.log.gz", "rt"):
        m = re.match(r"SUBDIAG start (\d+) (\S+) t (\S+) nodes (\d+) int (\d+) fixed (\d+) cont (\d+) fixed (\d+) rows (\d+) target (\S+) cutoff (\S+) offset (\S+) lb (\S+) maxnodes (\d+)", l)
        if m: st[int(m[1])] = dict(k=int(m[1]), kind=m[2], t=float(m[3]), at=int(m[4]), nint=int(m[5]), fix=int(m[6]), ncont=int(m[7]), cfix=int(m[8]), rows=int(m[9]), cutoff=float(m[11]), lb=float(m[13]), maxn=int(m[14])); continue
        m = re.match(r"SUBDIAG end (\d+) (\S+) t (\S+) used (\S+) status (\d+) nodes (\d+) obj (\S+) lpiters (\S+) maxlevel (\d+)", l)
        if m: out.append(dict(st[int(m[1])], used=float(m[4]), status=int(m[5]), nodes=int(m[6]), obj=float(m[7]), it=int(m[8]), lev=int(m[9])))
    return out


def ours(p):
    out, cur, lab = [], None, []
    for l in gzip.open(D / f"logs1/{p}_ours.log.gz", "rt"):
        m = re.search(r"sub-MIP dump \S*/(\d+)\.mps: rows (\d+), free integer columns (\d+) of (\d+) \(cutoff (\S+), (\S+)s\)", l)
        if m: cur = dict(k=int(m[1]), kind="?", t=float(m[6]), nint=int(m[4]), fix=int(m[4]) - int(m[3]), rows=int(m[2]), cutoff=float(m[5])); lab.append(cur); continue
        m = re.search(r"sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (\S+), bound (\S+), (\S+)s, (\d+) LP iterations", l)
        if m and cur:
            o = re.search(r"Some\((\S+?)\)", m[5]); cur.update(status=m[3], nodes=int(m[4]), obj=float(o[1]) if o else float("inf"), used=float(m[7]), it=int(m[8])); out.append(cur); cur = None; continue
        m = re.search(r"new incumbent (\S+) at node (\d+) \((\S+)s\) \[(.*)\]", l)
        if m and out and out[-1]["kind"] == "?" and abs(float(m[1]) - out[-1]["obj"]) < 1e-6 * max(1, abs(out[-1]["obj"])): out[-1]["kind"] = m[4]
        m = re.search(r"MIP:   SUBFIX (RENS|RINS) try", l) or re.search(r"root heuristic ([\w ]+): (?:found|none|no)", l)
        if m:
            for x in out:
                if x["kind"] == "?": x["kind"] = m[1]
    return out


if __name__ == "__main__":
    R = [json.loads(l) for l in open(D / "res1.jsonl")]; ps = list(dict.fromkeys(r["problem"] for r in R))
    if len(sys.argv) > 1: ps = sys.argv[1].split(",")
    for p in ps:
        r = {x["solver"]: x["result"] for x in R if x["problem"] == p}
        if len(r) < 2: continue
        print(f"\n### {p}: 当方 {r['ours']['status']} {r['ours']['objective']} {r['ours']['time']:.1f}s n{r['ours']['nodes']} / HiGHS {r['highs']['status']} {r['highs']['objective']} {r['highs']['time']:.1f}s n{r['highs']['nodes']}")
        for nm, L in (("H", highs(p)), ("当", ours(p))):
            for x in L[:14]:
                print(f"{nm}{x['k']:<3} {x['kind']:22.22s} t{x['t']:7.1f} 固定 {x['fix']}/{x['nint']} ({x['fix']/max(x['nint'],1):.2f}) 行 {x['rows']} 打切 {x['cutoff']:.7g} → {x['obj']:.8g} n{x['nodes']} {x['used']:.2f}s it{x['it']} st {x['status']}" + (f" 段{x['lev']}" if 'lev' in x else ""))

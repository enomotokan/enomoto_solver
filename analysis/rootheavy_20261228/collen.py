"""IPM_NORMAL_LB が当てはまる LP の見当: MPS を流し読みして、列ごとの非零の数から正規方程式の演算量の下限 k(k+1)(2k+1)/6 を出す (前処理の前の形)。
kkt.rs の dense_cols_of と同じ規則で外す列を除き、スラック (等式でない行ごとに 1 本) も数える。下限が 1e9 以上なら「当てはまり得る」(拡大系の 4 倍を越えるかは走らせて見る)。
python3 -I collen.py <出力.jsonl> cache <.miplib_cache> | python3 -I collen.py <出力.jsonl> mitt <置き場 (落とした bz2 を残す)> <リポジトリの根>"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
AWK = r'''/^[A-Z]/{s=$1;next} s=="ROWS"{if($1=="N"){ob[$2]=1}else{m++; if($1!="E")q++} next}
s=="COLUMNS"{if($0 ~ /MARKER/)next; if($1!=c){if(c!="")h[k]++; c=$1;k=0;n++} if(!($2 in ob)&&$3+0!=0){k++;w[$2]++} if(NF>=5&&!($4 in ob)&&$5+0!=0){k++;w[$4]++}}
END{if(c!="")h[k]++; print m+0,q+0,n+0; for(i in h)print i,h[i]; print "T"; for(i in w)g[w[i]]++; for(i in g)print i,g[i]}'''
def judge(txt):
    A, _, B = txt.partition("T\n"); m, q, n = map(int, (A.split("\n")[0] + " 0 0 0").split()[:3]) if A.strip() else (0, 0, 0)
    r = side(A); t = side(f"{n} 0 {m}\n" + B)  # 双対化した形 (行と列を入れ替え、スラックは数えない見当)
    r.update({"t_" + k: t[k] for k in ("k", "dense", "lb", "trip")}); return r
def side(txt):
    L = txt.split("\n"); m, q, n = map(int, (L[0] + " 0 0 0").split()[:3]) if L[0].strip() else (0, 0, 0)
    H = {int(a): int(b) for a, b in (x.split() for x in L[1:] if x.strip())}; H[1] = H.get(1, 0) + q
    nn = sum(k * v for k, v in H.items()); N = sum(H.values()); thr = max(50, 10 * nn / max(N, 1))
    P = lambda k: k * (k + 1) // 2
    dn = sum(v for k, v in H.items() if k > thr); dp = sum(P(k) * v for k, v in H.items() if k > thr); ap = sum(P(k) * v for k, v in H.items())
    out = not (m < 1000 or dp < 4 * (ap - dp) or dn > 1000 or dn * m > 50_000_000)
    k = max([k for k, v in H.items() if v and not (out and k > thr)] or [0])
    return dict(m=m, n=n, nnz=nn - q, kmax=max(H), dense=dn if out else 0, k=k, lb=k * (k + 1) * (2 * k + 1) / 6, trip=ap - (dp if out else 0))
out = open(sys.argv[1], "a"); done = {json.loads(l)["p"] for l in open(sys.argv[1])}
if sys.argv[2] == "cache":
    fs = sorted(f for f in os.listdir(sys.argv[3]) if f.endswith(".mps") and "__" not in f and f[:-4] not in done)
    def one(f): return f[:-4], subprocess.run(["awk", AWK, os.path.join(sys.argv[3], f)], capture_output=True, text=True).stdout
    with ThreadPoolExecutor(3) as ex:
        for p, t in ex.map(one, fs): out.write(json.dumps(dict(p=p, set="miplib", **judge(t))) + "\n"); out.flush()
else:
    d, root = sys.argv[3], sys.argv[4]; os.makedirs(d, exist_ok=True); sys.path.insert(0, root + "/scripts")
    from netlib_fetch import ensure_emps; from pathlib import Path
    emps = str(ensure_emps(Path(d), network=True)); src = open(root + "/scripts/run_mittelmann_benchmark.py").read()
    for p, rel, *z in re.findall(r'^    \("([^"]+)", "([^"]+)", (\d+), (\d+), (\d+)\),', src, re.M):
        if p in done or int(z[2]) > 50_000_000: continue
        f = os.path.join(d, p + (".mps.bz2" if rel.endswith(".mps.bz2") else ".bz2"))
        if not os.path.exists(f):
            r = subprocess.run(["curl", "-sSf", "--retry", "3", "-o", f + ".part", "https://plato.asu.edu/ftp/lptestset/" + rel])
            if r.returncode: print(p, "落とせない", flush=True); continue
            os.rename(f + ".part", f)
        dec = f"bzcat '{f}'" + ("" if f.endswith(".mps.bz2") else f" > '{d}/x.emps' && '{emps}' '{d}/x.emps'")
        t = subprocess.run(["bash", "-c", f"({dec}) | awk \"$AWK\""], env=dict(os.environ, AWK=AWK), capture_output=True, text=True).stdout
        r = judge(t); r["want"] = [int(v) for v in z]; out.write(json.dumps(dict(p=p, set="mittelmann", **r)) + "\n"); out.flush(); print(p, r, flush=True)

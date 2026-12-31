"""最適解の用意: python3 getsol.py <置く所>。各問題の MPS と MIPLIB の .sol を取り、値の並び (<置く所>/<問題>.txt) を書く。highspy は読み込みと確かめだけに使う。
読み方は ../proofcmp_20261222/sol.py。.sol は番号の大きい物ほど新しい提出なので、詳細の頁に並ぶ番号を全部取り、目的値が最適に一番近く違反の小さいものを選ぶ。"""
import json, re, sys, urllib.request
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; S = Path(sys.argv[1]).resolve(); (S / "sol").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(D.parent / "proofcmp_20261222")); sys.path.insert(0, str(W / "scripts"))
import sol, run_miplib_benchmark as rb
sol.D = S; G = json.load(open(D / "groups.json")); U = "https://miplib.zib.de/"
I = {p: v for p, v in json.load(open(D / "solinfo.json")).items() if "err" not in v and (S / f"{p}.txt").exists()} if (D / "solinfo.json").exists() else {}  # 取れた問題は飛ばす
for g in "AB":
    J = []
    for p in G[g]:
        if p in I: J.append(p); continue
        opt = G["info"][p]["opt"]; best = None; err = None
        try:
            rb.fetch(p, W / ".miplib_cache")
            html = urllib.request.urlopen(U + f"instance_details_{p}.html", timeout=60).read().decode("utf-8", "replace")
            nums = sorted({int(n) for n in re.findall(rf"downloads/solutions/{re.escape(p)}/(\d+)/", html)}) or [1]
            for n in nums:
                (S / "sol" / f"{p}.sol.gz").write_bytes(urllib.request.urlopen(U + f"downloads/solutions/{p}/{n}/{p}.sol.gz", timeout=60).read())
                x, o, rv, iv, bv = sol.dense(p); key = (abs(o - opt) > 1e-6 * max(1, abs(opt)), max(rv, iv, bv) > 1e-6, max(rv, iv, bv))
                if best is None or key < best[0]: best = (key, n, o, rv, iv, bv, x)
        except Exception as e: err = repr(e)
        if best is None: print(g, p, "失敗", err, flush=True); I[p] = dict(err=err); continue
        key, n, o, rv, iv, bv, x = best; x = [float(v) for v in x]
        q = S / f"{p}.txt"; q.write_text("\n".join(map(repr, x)) + "\n")
        print(g, p, "番号", n, "目的", o, "最適", opt, "違反 %.1e %.1e %.1e" % (rv, iv, bv), "注意" if key[0] or key[1] else "", flush=True)
        I[p] = dict(n=n, obj=o, opt=opt, row=rv, int=iv, bnd=bv); J.append(p)
json.dump(I, open(D / "solinfo.json", "w"), indent=0)

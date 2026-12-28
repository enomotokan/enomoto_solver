"""誤答の例を作る: python3 mkdist.py 作業木 解の置き場 出力先 → 出力先/d3.mps・d4.mps (neos-3656078-kumeu の並べ替えの種 3・4 の目的を MIPLIB の解からの距離に替えたもの。最適は -定数 = -82082)"""
import subprocess, sys
from pathlib import Path
F = Path(__file__).resolve().parent / "keep.py"; out = Path(sys.argv[3]).resolve(); out.mkdir(exist_ok=True); sys.argv = ["keep.py", sys.argv[1], sys.argv[2], str(out / "none.jsonl")]
g = {"__file__": str(F), "__name__": "keep"}; exec(F.read_text().split("qs = [int")[0], g); p = "neos-3656078-kumeu"
for q in (3, 4):
    t = out / "p.mps"; subprocess.run([sys.executable, "-I", str(g["WT"] / "analysis/frac_20261226/permute_mps.py"), str(g["C"] / f"{p}.mps"), str(t), str(q)], check=True)
    print("種", q, "(列, 目的の列, 定数, 解の破れ)", g["rewrite"](t, out / f"d{q}.mps", g["SOL"] / f"{p}.sol.gz")); t.unlink()

"""問題を選ぶ: MIP は 240 問から P58 を除いて種 20270102 で 60 問、LP は手持ちの 268 本 (MIPLIB の LP 緩和 236 + Mittelmann 32) から種 20270103 で 60 本。"""
import json, random
from pathlib import Path
H = Path(__file__).resolve().parents[1]; A = H.parent; P = set((H / "p58.txt").read_text().split())
S = sorted(set(json.load(open(A / "rel240g_20261228/problems.json"))["all"]) - P); M = random.Random(20270102).sample(S, 60); (H / "r60.txt").write_text("\n".join(M) + "\n")
L = [(p, "miplib") for p in (A / "lp4t_20270101/probs236.txt").read_text().split()] + [(l.split()[0], "mitt") for l in open(A / "lp4t_20270101/probs_mitt.txt") if l.strip()]
K = random.Random(20270103).sample(sorted(L), 60); (H / "lp60.txt").write_text("".join(f"{p} {s}\n" for p, s in K))
print(len(S), len(M), len(L), len(K), sum(s == "mitt" for _, s in K), "r30 と重なる", len(set(M) & set(json.load(open(A / "verdiff_20261231/pick30.json")))))

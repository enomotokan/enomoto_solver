"""(c) の 40 問を引いて固定する: 手元の 256 問から P58 と数え上げの問題 (選んだ・確かめ用・足した 3 問) を除き、乱数の種 20261231 で 40 問"""
import json, os, random
R = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/../.."); K = json.load(open(R + "/analysis/chaincnt_20261231/pick.json"))
A = sorted(json.loads(l)["p"] for l in open(R + "/analysis/chaincnt_20261231/cntc.jsonl")); P = json.load(open(R + "/analysis/lcggain_20261208/p58.json")); P = list(P)
cnt = sorted({json.loads(l)["p"] for l in open(R + "/analysis/chaincnt_20261231/a.jsonl")}); used = set(cnt) | {"30n20b8", "neos-1456979", "physiciansched6-2"} | set(K["sel"] + K["chk_tour"] + K["chk_clq"])
C = [p for p in A if p not in used and p not in P]; X = sorted(random.Random(20261231).sample(C, 40))
json.dump({"a": cnt, "p58": P, "c": X}, open(R + "/analysis/fjeject_20261231/probs.json", "w"), indent=0); print(len(A), len(P), len(cnt), len(C), X)

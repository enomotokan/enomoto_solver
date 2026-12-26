"""scaled.jsonl の表 (係数が ±1 でないクリーク行がある問題だけ)"""
import json, sys
d = [json.loads(l) for l in open(sys.argv[1])]
ok = [r for r in d if "m" in r]
print("問題", len(d), "数えた", len(ok), "ある", sum(r["scaled"] > 0 for r in ok))
print("| 問題 | 行 | ±1 のクリーク行 | ±1 でない | うち 2 列 | 今すぐ消せる | その他の 2 列 |\n|---|---|---|---|---|---|---|")
for r in sorted(ok, key=lambda r: -r["scaled"] / r["m"] if r["m"] else 0):
    if r["scaled"] or r["other2"]:
        print("|", " | ".join(str(r[k]) for k in ("p", "m", "unit", "scaled", "nlen2", "dom", "other2")), "|")

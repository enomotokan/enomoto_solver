"""今の既定の部品が前処理で実際に何かを変えた問題の数: python3 hits.py <dump.jsonl>。ログの主な数のどれかが 0 でない行がある問題を数える。"""
import json, re, sys
from pathlib import Path
H = set(json.load(open(Path(__file__).resolve().parent / "hold100.json"))["sel"])
K = {"VUBAGG (x = y にまとめた列)": r"VUBAGG ([1-9]\d*) columns", "DUALEQ (等式になった行)": r"DUALEQ made ([1-9]\d*)", "DUALEQ_CS": r"DUALEQ_CS=1: ([1-9]\d*)", "FOLD": r"MIP_FOLD: n \d+ ->", "CLRSYM": r"CLRSYM: ([1-9]\d*) classes",
     "CONGFIX (固定か締め)": r"CONGFIX: .*(?:fixed|tightened) [1-9]", "HNFPRE (整数の等式の塊)": r"HNFPRE: round \d+ .*rank [1-9]", "HNFPRE (締めた列)": r"HNFPRE: round \d+ tightened [1-9]", "HNFPRE_LAT_K": r"HNFPRE_LAT_K",
     "LIFTSPP (持ち上げた行)": r"LIFTSPP: lifted [1-9]", "VBLIFT l": r"VBLIFT l: dropped [1-9]", "VBLIFT m": r"VBLIFT m: merged .*into [1-9]", "VALLINK": r"VALLINK e: linked", "PAIRROW (辺)": r"PAIRROW: .*new conflict pairs [1-9]", "INTPROBE (締めた列)": r"INTPROBE a: .*?; [1-9]\d* integer columns tightened",
     "ROWDOM (支配された側)": r"ROWDOM: [1-9]\d* dominated"}
d = [json.loads(l) for l in open(sys.argv[1])]; d = [r for r in d if r["log"]]; n1 = sum(r["p"] in H for r in d); print(f"| 部品 | 256 問 ({len(d)-n1} 問を見た) | 新しい 100 問 ({n1} 問を見た) | 例 |\n|---|---|---|---|")
for k, e in K.items():
    h = [r["p"] for r in d if any(re.search(e, l) for l in r["log"])]; a = [p for p in h if p not in H]; print(f"| {k} | {len(h)-len(a)} | {len(a)} | {', '.join(h[:6])} |")

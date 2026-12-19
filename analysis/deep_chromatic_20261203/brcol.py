"""`ENOMOTO_MIP_DEBUG_BRCOL=1` のログから、分枝した列が鎖のどの部品 (12 節点のブロック) の辺か、色の列 (c0〜c3) かを数える (README の 4 節)。
前処理は列の番号を保ち、この問題では列も消えないので、列の番号は MPS の列の順。
使い方: python analysis/deep_chromatic_20261203/brcol.py 問題名 ログ
"""
import collections
import re
import sys

name, log = sys.argv[1], sys.argv[2]
cols = []
sec = None
for l in open(f".miplib_cache/{name}.mps"):
    if not l[:1].isspace():
        sec = l.split()[0] if l.strip() else sec
        if sec == "RHS":
            break
        continue
    t = l.split()
    if sec == "COLUMNS" and t and "MARKER" not in l and (not cols or cols[-1] != t[0]):
        cols.append(t[0])


def block(c):
    m = re.match(r"x(\d+)_(\d+)_(\d)", c)
    return ("色", c) if not m else (min(int(m.group(1)), int(m.group(2))) // 12, int(m.group(3)))


br = []
for l in open(log):
    m = re.match(r"BRCOL depth (\d+) col (\d+)", l)
    if m:
        br.append((int(m.group(1)), block(cols[int(m.group(2))])))
print("分枝", len(br))
bl = collections.Counter(b[1][0] for b in br)
print("部品ごとの分枝の数 (多い順 15)", bl.most_common(15))
print("端の部品 (0 と最後) への分枝", bl.get(0, 0), bl.get(max(k for k in bl if k != "色"), 0) if any(k != "色" for k in bl) else 0)
first0 = next((i for i, b in enumerate(br) if b[1][0] == 0), None)
print("部品 0 への最初の分枝は何番目か", first0, "深さ", br[first0][0] if first0 is not None else None)
print("最初の 20 の分枝", [(d, b) for d, b in br[:20]])
print("深さの分布", sorted(collections.Counter(d // 50 * 50 for d, _ in br).items()))

"""perf annotate -l の出力から、1 関数の熱い命令の上位と、その命令の直前の元の行を出す。
python annot.py perf.data 記号の部分文字列 [上位の数] → 標準出力 (割合 命令 ← 元の行)。命令の種類ごとの標本の割合 (読み込み・FP・分岐など) も出す"""
import re, subprocess, sys
P = "/usr/lib/linux-tools/6.8.0-155-generic/perf"
data, pat = sys.argv[1], sys.argv[2]
k = int(sys.argv[3]) if len(sys.argv) > 3 else 10
rep = subprocess.run([P, "report", "-i", data, "--no-children", "--sort", "symbol", "--stdio"], capture_output=True, text=True).stdout
sym = next((l.split()[2] for l in rep.splitlines() if re.match(r"\s+[\d.]+%", l) and pat in l), None)
if not sym:
    print("記号なし", pat); sys.exit()
tot = next(float(l.split()[0][:-1]) for l in rep.splitlines() if re.match(r"\s+[\d.]+%", l) and sym in l)
out = subprocess.run([P, "annotate", "-i", data, "--stdio", "-l", sym], capture_output=True, text=True).stdout
src, rows = "", []
kinds = {"読み込みを伴う": 0.0, "FP 演算": 0.0, "分岐": 0.0, "ほか": 0.0}
for l in out.splitlines():
    m = re.match(r"\s+:\s+\d+\s+(.*)", l)
    if m and m.group(1).strip():
        src = m.group(1).strip()[:110]; continue
    m = re.match(r"\s+([\d.]+) :\s+([0-9a-f]+):\s+(.*?)(?:\s+//.*)?$", l)
    if m:
        p, ins = float(m.group(1)), m.group(3).strip()
        rows.append((p, ins[:60], src))
        op = ins.split()[0] if ins else ""
        if op.startswith("j"):
            kinds["分岐"] += p
        elif re.search(r"(sd|pd|ss|ps)$", op) and not op.startswith("mov"):
            kinds["FP 演算"] += p
        elif "(" in ins and op.startswith(("mov", "cmp", "add", "sub", "ucomi", "and", "or", "test", "lea")) and not op.startswith("lea"):
            kinds["読み込みを伴う"] += p
        else:
            kinds["ほか"] += p
print(f"## {pat} (全体の {tot:.1f}%)  命令の種類ごと: " + "、".join(f"{a} {b:.0f}%" for a, b in kinds.items()))
for p, ins, s in sorted(rows, key=lambda r: -r[0])[:k]:
    print(f"  {p:5.1f}%  {ins:<45} ← {s}")

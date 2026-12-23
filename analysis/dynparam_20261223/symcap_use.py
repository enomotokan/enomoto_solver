"""候補 W (symcap.md): 既存のログ (analysis/noinc_20261222/logs_p58、P58・1T・300 秒・種 1、版 ec7f03d696) から、前処理の頭 (front)・行だけの群 (row) の
検出の成果 (front: 省いた探り・軌道で広げた固定と同値、row: 支配のカットの数) と秒、上限で止まった探りを数える。使い方: python3 symcap_use.py"""
import glob, gzip, re
from pathlib import Path
R = Path(__file__).resolve().parents[2]
tot = 0
print("問題 | front 生成元 (使えた) 止 | front 成果 (省いた探り, 固定, 同値) | row 生成元 秒 止 | 支配のカット | 主")
for f in sorted(glob.glob(str(R / "analysis/noinc_20261222/logs_p58/p58_def_*_s1_*"))):
    p = f.split("p58_def_")[1].split("_s1_")[0]; stop = False; main = k = 0
    fg = fs = fu = rg = rs = rst = dom = fin = None
    for l in gzip.open(f, "rt", errors="replace"):
        if "SYMSIGN true" in l and fin is None: main, k = 1, 0
        if "symmetry: refinement " in l: k += 1; stop = False
        if "SYMPRE probe" in l and "stopped" in l:
            stop = True
            if main and k == 1 and fin is None: print("  主の探りが上限で止まった:", p)
        if (g := re.search(r"front of the presolve: (\d+) gen", l)): fg, fs = int(g[1]), stop
        if (g := re.search(r"holding in the last round (\d+)\), probes skipped by the orbit representatives (\d+), fixings (\d+) -> (\d+) and equivalences (\d+) -> (\d+)", l)):
            v = [int(x) for x in g.groups()]; fu = (v[0], v[1], v[3] - v[2], v[5] - v[4])
        if (g := re.search(r"G_row for the heuristic: (\d+) generators \(([\d.]+)s", l)) and rg is None: rg, rs, rst = int(g[1]), float(g[2]), stop; tot += rs
        if (g := re.search(r"ROWSYMH dom: .* rounds (\d+) cuts (\d+)", l)): dom = (dom or 0) + int(g[2])
        if (g := re.search(r"MIP: symmetry: (none|\d+ generators)", l)) and fin is None: fin = g[1]
    if fs or rst or (fu and any(fu[1:])) or dom: print(p, "|", fg, fu and fu[0], "止" if fs else "", "|", fu and fu[1:], "|", rg, rs, "止" if rst else "", "|", dom, "|", fin)
print("row の検出の秒の合計", round(tot, 2))

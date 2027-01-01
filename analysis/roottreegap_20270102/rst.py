"""当方の既定 (def4: 4T・種 1・120 秒) で、木の再スタートが全体の何節目に何回起きたか: python3 rst.py → rst.md"""
import gzip, re
from common import *
O = ["| 問題 | 木の再スタート | 全体の節 (この求解で) / 秒 / 新しく固まった整数列 | 下界 前 → 次の木の始め | 見張りが止めた回数 |", "|---|---|---|---|---|"]; k = 0
for p in C + B:
    L = [l.strip() for l in gzip.open(D / f"logs/def4_{p}.log.gz", "rt", errors="replace")]; last = None; E = []; g = 0
    for l in L:
        if m := re.search(r"TCTRACE .* restarts (\d+) nodes (\d+) open \d+ glb (\S+)", l):
            if E and E[-1][-1] is None and int(m[1]) > E[-1][0]: E[-1][-1] = float(m[3])
            last = (int(m[1]), int(m[2]), float(m[3]))
        elif m := re.search(r"^@(\S+) MIP: TREE restart: (\d+) newly", l): E.append([last[0] if last else 0, last[1] if last else 0, float(m[1]), int(m[2]), last and last[2], None])
        elif "TRSTAT" in l and re.search(r"guard.*(stop|skip|hold|refus|blocked)", l): g += 1
    k += bool(E); O.append(f"| {short(p)} | {len(E)} | " + "、".join(f"{n}節 / {t:.0f}s / {f}" for _, n, t, f, _, _ in E) + " | " + "、".join(f"{a:.6g} → {b:.6g}" if None not in (a, b) else "?" for *_, a, b in E) + f" | {g} |")
O.append(f"\n起きた問題 {k} / {len(C + B)}"); (D / "rst.md").write_text("\n".join(O) + "\n"); print("\n".join(O))

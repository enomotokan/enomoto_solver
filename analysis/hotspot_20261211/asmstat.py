"""熱い関数の機械語の形を数える (objdump)。python asmstat.py _core.so 記号の部分文字列...
記号ごと (部分文字列に当たる記号のうち最大のもの): 命令数、パックの浮動小数点 (xmm/ymm の pd/ps)、スカラーの浮動小数点 (sd/ss)、
除算 (div[sp]d)、ymm を使う命令、境界検査 (panic_bounds_check の呼び出し)、ほかの panic、floor・powi などの関数呼び出しの数。"""
import re, subprocess, sys

so = sys.argv[1]
syms = {}
for l in subprocess.run(["nm", "-S", "--defined-only", so], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 4:
        syms[p[3]] = (int(p[0], 16), int(p[1], 16))
print("| 記号 | 大きさ | 命令 | パック FP | スカラー FP | 除算 | ymm | 境界検査 | ほかの panic | 呼び出し (主なもの) |")
print("|---|---|---|---|---|---|---|---|---|---|")
for pat in sys.argv[2:]:
    cand = [(s, v) for s, v in syms.items() if pat in s]
    if not cand:
        print(f"| {pat} | なし |"); continue
    s, (a, n) = max(cand, key=lambda x: x[1][1])
    out = subprocess.run(["objdump", "-d", "--no-show-raw-insn", f"--start-address={a:#x}", f"--stop-address={a+n:#x}", so], capture_output=True, text=True).stdout
    ins = [l.split("\t", 1)[1] for l in out.splitlines() if re.match(r"\s+[0-9a-f]+:\t", l)]
    op = lambda i: i.split()[0] if i.split() else ""
    packed = sum(1 for i in ins if re.match(r"v?(add|sub|mul|div|max|min|sqrt|fmadd\w*|fnmadd\w*|and|or|xor|blendv|cmp\w*|round)p[sd]\b", op(i)))
    scalar = sum(1 for i in ins if re.match(r"v?(add|sub|mul|div|max|min|sqrt|fmadd\w*|fnmadd\w*|cmp\w*|round|ucomi|comi)s[sd]\b", op(i)))
    div = sum(1 for i in ins if re.match(r"v?div[sp][sd]", op(i)))
    ymm = sum(1 for i in ins if "%ymm" in i)
    calls = [i for i in ins if op(i) == "call"]
    bc = sum(1 for c in calls if "panic_bounds_check" in c)
    pan = sum(1 for c in calls if "panic" in c and "panic_bounds_check" not in c)
    named = {}
    for c in calls:
        m = re.search(r"<([^>+]+)", c)
        nm = m.group(1) if m else "間接"
        for key in ("floor", "powidf2", "malloc", "memcpy", "memmove", "memset", "rust_alloc", "rust_dealloc", "exp", "log", "sqrt", "间接"):
            if key in nm:
                named[key] = named.get(key, 0) + 1
        if nm == "間接" or "*" in c:
            named["間接"] = named.get("間接", 0) + 1
    short = re.sub(r"^_R.*?(\d+[A-Za-z_]\w*)$", r"\1", s)[-50:]
    print(f"| {pat} | {n} | {len(ins)} | {packed} | {scalar} | {div} | {ymm} | {bc} | {pan} | {', '.join(f'{k} {v}' for k, v in named.items())} |")

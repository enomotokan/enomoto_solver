"""ROOTRESTART2 の判定を、前処理の手間の数え漏れを直した再スタートの手間で数え直す (反事実の数え、解き方は変えない)。
python3 rr2_recount.py <tickleak_pre の jsonl> <ログ (gz) ...>
ログの `ROOTRESTART2 <tag>: next stage W s x shrink S vs restart cost C s (estimated|measured) (cut loop K s): sigmoid g -> restart B` の行ごとに、
C' = C + (前処理の CPU − 前処理の手間) (問題ごと、tickleak_pre の外側の前処理) として W·S ≥ C' かを見直す (1T の判定は手間の秒なので、
前処理の分を CPU の秒に置き換えた値)。measured (前の再スタートの実測) にも同じ差を足す (再スタートの後の前処理も同じ割合で漏れるとみる)。"""
import gzip, json, re, sys
pre = {r["problem"]: r for r in map(json.loads, open(sys.argv[1])) if r.get("cpu") is not None}
RX = re.compile(r"MIP: ROOTRESTART2 (.+?): next stage ([0-9.]+)s x shrink ([0-9.]+) vs restart cost ([0-9.]+)s \((estimated|measured)\).*-> restart (true|false)")
n = flip_tf = flip_ft = 0; per = {}
for f in sys.argv[2:]:
    p = f.split("/")[-1].split("_s1_")[0]
    if p not in pre: continue
    add = max(pre[p]["cpu"] - pre[p]["ticks"], 0.0)
    for l in gzip.open(f, "rt", errors="replace"):
        m = RX.search(l)
        if not m: continue
        w, s, c = float(m.group(2)), float(m.group(3)), float(m.group(4)); b = m.group(6) == "true"
        b2 = w * s >= c + add
        n += 1
        if b and not b2: flip_tf += 1; per.setdefault(p, []).append(f"{m.group(1)} true→false ({w*s:.2f} vs {c:.2f}+{add:.2f})")
        if not b and b2: flip_ft += 1
print(f"判定 {n} 回、直すと 再スタート→しない {flip_tf}、しない→する {flip_ft}")
for p, v in per.items(): print(" ", p, v[:4])

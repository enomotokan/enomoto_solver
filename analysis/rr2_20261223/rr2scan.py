"""ROOTRESTART2 の根の最後の判定を、既存の当方の全ログ (ENOMOTO_MIP_LOG=1) から拾う: python3 rr2scan.py <ログ.gz> ... > 表
1 本のログ (最初の行が結果の JSON) につき、最初の `ROOTRESTART2 end:` の判定 (再スタートの前の根) について:
見積もり w (next stage の秒)・縮む割合 s・再スタートの手間 C・判定、直前の `restart check` の新たな固定 / 根で自由な整数列、
木に入った時刻 (最初の `TRSTAT: tree start outer`)、実際の木の秒 (結果の秒 − 木に入った時刻。時間切れなら下限)、
その後の再スタートの回数 (`MIP: restart k (`) と最初の時刻 (このソルバーの秒)、結果の状態と秒"""
import gzip, json, re, sys
from pathlib import Path
END = re.compile(r"^MIP: ROOTRESTART2 end: next stage ([0-9.]+)s x shrink ([0-9.eE+-]+) vs restart cost ([0-9.]+)s.*sigmoid ([0-9.]+) -> restart (true|false)")
TW = re.compile(r"^MIP: ROOTRESTART2 tree work: ([0-9.]+)s \(([^;]+);")
CHK = re.compile(r"^MIP: restart check: newly fixed (\d+), integer columns (\d+), free at the root (\d+), threshold ([0-9.]+)")
TS = re.compile(r"^TRSTAT: tree start outer ([0-9.]+)")
RS = re.compile(r"^MIP: restart (\d+) \((\d+) of (\d+) integer columns newly fixed.*\(([0-9.]+)s\)")
print("ログ\t状態\t秒\t理由\t見積もり w\t縮み s\t手間 C\tσ\t判定\t固定\t自由\t閾値\t木に入る秒\t実際の木の秒\t後の再スタート\t最初の後の再スタート (固定, 秒)")
for f in sys.argv[1:]:
    try: lines = gzip.open(f, "rt", errors="replace").read().splitlines()
    except OSError: continue
    if not lines or not lines[0].startswith("{"): continue
    res = json.loads(lines[0]); st = res.get("status"); T = res.get("time") or 0
    end = tw = chk = ts = None; rs = []
    for l in lines:
        if end is None:
            m = CHK.match(l)
            if m: chk = m
            m = TW.match(l)
            if m: tw = m
            m = END.match(l)
            if m: end = m; continue
        if end is not None and ts is None:
            m = TS.match(l)
            if m: ts = float(m[1])
        m = RS.match(l)
        if m: rs.append(m)
    if end is None: continue
    tree = T - ts if ts is not None else float("nan")
    r0 = f"({rs[0][2]}, {float(rs[0][4]):.1f})" if rs else "-"
    print("\t".join(map(str, [Path(f).name.replace("_ours.log.gz", ""), st, f"{T:.1f}", tw[2] if tw else "?", end[1], end[2], end[3], end[4], end[5], chk[1] if chk else "?", chk[3] if chk else "?", chk[4] if chk else "?", f"{ts:.1f}" if ts is not None else "-", f"{tree:.1f}", len(rs), r0])))

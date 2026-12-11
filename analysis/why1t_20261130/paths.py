"""why1t: ログから道筋を抜き出す。

各回について、再開始 (根・木の中)、TRSTAT (木の中で再開始を決めた時の状態)、
暫定解の推移、最後の区間の node diag、basis nb diag (ノードの最初の LP の反復数) を一行ずつ出す。
使い方: python paths.py LOGDIR [prefix]
"""
import gzip, re, sys
from pathlib import Path

def summarize(path):
    out = []
    seg = 0
    for line in gzip.open(path, "rt", errors="replace"):
        if m := re.match(r"MIP: new incumbent (\S+) at node (\d+) \((\S+)s\) \[(.*)\]", line):
            out.append(f"  inc  seg{seg} {float(m[1]):.4f} node {m[2]} t {m[3]} [{m[4]}]")
        elif m := re.match(r"MIP: TREE restart: (\d+) newly fixed integer columns at node (\d+) \((\S+)s\)", line):
            out.append(f"  TREE restart seg{seg} fixed {m[1]} node {m[2]} t {m[3]}")
        elif m := re.match(r"MIP: restart (\d+) \((\d+) of \d+ integer columns newly fixed at the root.*\((\S+)s\)", line):
            seg = int(m[1])
            out.append(f"  restart {m[1]} fixed {m[2]} t {m[3]}")
        elif line.startswith("TRSTAT"):
            f = dict(re.findall(r"(\w+) (\S+)", line))
            out.append(f"  TRSTAT outer {f.get('outer')} nodes {f.get('nodes')} open {f.get('open')} lb {f.get('lb')} ub {f.get('ub')} gap {f.get('gap')} newly {f.get('newly')}")
        elif "TREEEFF g:" in line:
            out.append("  " + line.strip()[5:][:110])
        elif "RSTCRIT" in line and "skipped" in line:
            out.append("  " + line.strip()[5:][:110])
        elif line.startswith("MIP: basis nb diag"):
            m = re.search(r"tree first LPs restored (\d+) iters (\d+) \((\S+)/LP\), others (\d+) iters (\d+) \((\S+)/LP\)", line)
            if m:
                out.append(f"  nbdiag restored {m[1]} ({m[3]}/LP) others {m[4]} ({m[6]}/LP)")
        elif line.startswith("MIP: node diag"):
            out.append("  " + line.strip()[5:][:120])
        elif m := re.match(r"MIP: solve returned (\S+) after (\S+)s", line):
            out.append(f"  end {m[1]} {m[2]}")
    return out

if __name__ == "__main__":
    d = Path(sys.argv[1]); pre = sys.argv[2] if len(sys.argv) > 2 else ""
    for p in sorted(d.glob(f"{pre}*.log.gz")):
        print(p.name)
        print("\n".join(summarize(p)))

def table(path):
    """一行の要約: 根の再開始数、木の再開始数 (ノード)、最後の区間の開始時刻、最適値の見つかった時刻 (通し)、
    最後の区間のノードと LP あたり反復、全体の時間。"""
    root_rs, tree_rs = 0, []
    incs = []  # (seg, local t, value)
    seg = 0; finish_local = None; total = None; nd = None; nb = None
    pending_tree = False
    seg_off = {0: 0.0}
    for line in gzip.open(path, "rt", errors="replace"):
        if m := re.match(r"MIP: new incumbent (\S+) at node (\d+) \((\S+)s\) \[(.*)\]", line):
            incs.append((seg, float(m[3]), float(m[1]), m[4], seg_off.get(seg, 0.0) + float(m[3])))
        elif m := re.match(r"MIP: TREE restart: (\d+) newly fixed integer columns at node (\d+)", line):
            tree_rs.append(f"{m[2]}n/{m[1]}f"); pending_tree = True
        elif m := re.match(r"MIP: restart (\d+) .*\((\S+)s\)$", line.strip()):
            seg_off[int(m[1])] = seg_off.get(seg, 0.0) + float(m[2])
            seg = int(m[1])
            if not pending_tree:
                root_rs += 1
            pending_tree = False
        elif m := re.match(r"MIP: finish done \((\S+)s\)", line):
            finish_local = float(m[1])
        elif m := re.match(r"MIP: solve returned \S+ after (\S+)s", line):
            total = float(m[1])
        elif line.startswith("MIP: node diag"):
            m = re.search(r"nodes (\d+) node LPs (\d+) .* iters (\d+) \((\S+)/LP\) LP secs (\S+)", line)
            nd = (int(m[1]), float(m[4]), float(m[5]))
    off = (total - finish_local) if (total and finish_local) else None
    best = min(i[2] for i in incs) if incs else None
    t_opt = None
    for i in incs:
        if best is not None and i[2] <= best + 1e-6:
            t_opt = (i[0], i[3]); t_opt_g = i[4]; break
    else:
        t_opt_g = None
    return dict(root=root_rs, tree=tree_rs, last_seg_start=off, t_opt=t_opt_g, t_opt_seg=t_opt, best=best,
                last_nodes=nd and nd[0], it_lp=nd and nd[1], lp_secs=nd and nd[2], total=total)

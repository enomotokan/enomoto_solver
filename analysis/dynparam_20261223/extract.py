#!/usr/bin/env python3
"""段 1 の下ごしらえ: src の中の決め打ちの値の候補を機械的に抜き出して raw.tsv に書く (判定はしない)。
- tunable!("名前", 既定, 型) の呼び出し (環境変数で上書きできる値)
- env_def!("名前", "既定") の呼び出し (既定で入る文字・印)
- src/params.rs の const (doc コメントの 1 行目を添える)
列: 種別 名前 既定 場所 関数 分担 説明。分担はファイル名と関数名・名前からの目安 (FVQq / HNG2 / 両 / ?)。
  python3 extract.py → raw.tsv"""
import re
from pathlib import Path
D = Path(__file__).resolve().parent; SRC = D.parents[1] / "src"
TUN = re.compile(r'tunable!\(\s*"([^"]+)"\s*,\s*([^,]+?)\s*,\s*([A-Za-z0-9_]+)\s*\)')
ENVD = re.compile(r'env_def!\(\s*"([^"]+)"\s*,\s*"([^"]*)"\s*\)')
CONST = re.compile(r'^\s*pub(?:\(crate\))?\s+const\s+([A-Z0-9_]+)\s*:\s*[^=]+=\s*([^;]+);')
FN = re.compile(r'^\s*(?:pub(?:\([a-z]+\))?\s+)?(?:const\s+)?fn\s+([a-z0-9_]+)')
# 分担の目安 (HEAD5 の分け方: FVQq = カット・分枝/ノード/潜り・伝播・LCG/節の共有・LP、HNG2 = 前処理・プロービング・LCG の前処理・根の段の流れ/再スタート・解探し/サブ MIP/FJ/ALNS)
F_FILES = r"cut|separation|sep|lift|cmir|hnfcut|lrncut|lscut|rcrow|rowkeep|propcut|pseudocost|queue|plunge|domain|prop|conflict|lcg(?!.*pre)|clause|knowscope|lbboard|lp|simplex|lu|slope|sparse|factor|rcstrong|nodeprof|replay|symdyn|rowsym|cwm|cutconf|cutmix|cutclq|latk|subb|sms|regprobe"
H_FILES = r"presolve|prelcg|prechain|premarg|pretime|linpre|probe|lazyprobe|prbord|fold|rowfold|symmetry|symkeep|clique|implint|heur|fj|alns|submip|blocklns|localmip|rootstop|rootlp|rootrecut|rootcpu|rlppu|hybrid|gapalloc|structype|network|mcf|hidnet|binpack|alldiff|interior_point|crossover|overrun|origchk|genlazy|objagg|objclq|carry|fixmore|lockfill|ibagg|lassoagg|hnf|eqlit|scceq|logic|compsplit|corerole|condlb|condrev|plsb|reflsym|clrsym|liftspp|snfmodk|sideflow|rbal|lsunify|propagg|proprepair|adapt|recutdiag|sepalloc|seplearn|idxset|alloc"
F_KEY = r"CUT|SEP|AGG|MIR|GOMORY|BRANCH|PSEUDO|RELIAB|SB_|STRONG|PLUNGE|DIVE|NODE|CHILD|QUEUE|PROP|CONFLICT|LCG|CLAUSE|LP_|SIMPLEX|REFACTOR|BASIS|DSE|PRICE|BOUNDFLIP|TOL"
H_KEY = r"PRESOLVE|PROBE|PROBING|RESTART|ROOT|HEUR|RINS|RENS|LNS|ALNS|FJ|SUBMIP|FEASPUMP|DIVEHEUR|SYM|ORBIT|CLIQUE|IPM|CROSSOVER|FOLD"
def area(path, fn, name):
    s = path.stem
    if re.search(H_FILES, s) and not re.search(r"^(lcg|lcgthread)$", s): return "HNG2"
    if re.search(F_FILES, s) and s not in ("solver", "mod"): return "FVQq"
    t = (fn or "").upper() + " " + name
    f, h = bool(re.search(F_KEY, t)), bool(re.search(H_KEY, t))
    return "FVQq" if f and not h else "HNG2" if h and not f else "?"
rows = []
pconst = {}
for p in sorted(SRC.rglob("*.rs")):
    rel = p.relative_to(SRC.parent); lines = p.read_text(errors="replace").splitlines(); fn = None; doc = []
    for i, l in enumerate(lines, 1):
        m = FN.match(l)
        if m: fn = m[1]
        if l.strip().startswith("///"): doc.append(l.strip()[3:].strip())
        elif p.name == "params.rs" and (m := CONST.match(l)):
            pconst[m[1]] = m[2].strip()
            rows.append(("const", m[1], m[2].strip(), f"{rel}:{i}", "", "", (doc[0] if doc else "")[:120])); doc = []; continue
        elif not l.strip().startswith("#["): doc = []
        for m in TUN.finditer(l): rows.append(("tunable", m[1], m[2], f"{rel}:{i}", fn or "", "", ""))
        for m in ENVD.finditer(l): rows.append(("env_def", m[1], m[2], f"{rel}:{i}", fn or "", "", ""))
out = ["種別\t名前\t既定\t場所\t関数\t分担\t説明"]
for k, n, v, loc, fn, _, doc in rows:
    if k == "tunable":
        v2 = v.split("::")[-1]
        if v2 in pconst: v = f"{v2}={pconst[v2]}"
    path = Path(loc.split(":")[0])
    a = area(path, fn, n) if k != "const" else ("FVQq" if re.search(r"simplex|lu|slope|sparse", loc) and "mip" not in loc else "?")
    out.append("\t".join([k, n, v, loc, fn or "-", a, doc or "-"]))
(D / "raw.tsv").write_text("\n".join(out) + "\n")
import collections
c = collections.Counter((r.split("\t")[0], r.split("\t")[5]) for r in out[1:])
print(len(out) - 1, sorted(c.items()))

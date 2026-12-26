"""recmp・bisect の共通: 秒と診断の行を除いたログの行"""
import re
import run_clock as rc
SK=re.compile(r'^(MIP: TRSTAT|TRSTAT|MIP: MEMCAP|MIP: ROWDOM|\{"status|MIP: PRELCG summary|MIP: leaves with|KILLED|MIP: LCGBANK summary|MIP: PRESOLVE profile|MIP:\s+\S+ nodes +\d+ open|EARLYHEUR|MIP: CLAUSELEN|MIP: node diag|MIP: adaptive node cuts|MIP: root LP recorded)|time cap check|CUTFLAT rate|rate .*e.*/s| cpu ')
def lines(g): return [rc.norm(l) for l in rc.read(g) if l.strip() and not SK.search(l)]
def first(x,y): return next((i for i,(u,v) in enumerate(zip(x,y)) if u!=v),None)

"""伺いの表の集計: python3 ask.py [結果]。種ごとに、根の LP の秒・解・下界・最大 RSS・発火の行を出す"""
import gzip, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
for d in sorted(map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else D / "res_ask.jsonl")), key=lambda d: (d["problem"], d["threads"], d["seed"], d["tag"])):
    r = d["result"]; t4 = "_t4" if d["threads"] == 4 else ""
    f = D.parent / f"lcgol_20261224/logs/{d['tag']}_{d['problem']}_s{d['seed']}{t4}_ours.log.gz"
    fired = sum("ROOTLP_CRASH fired" in l for l in gzip.open(f, "rt", errors="replace"))
    print(f"{d['problem']:14} {d['threads']}T 種{d['seed']} {d['tag']:8} {r['status']:11} 根LP {r.get('root_lp_time') or 0:6.1f} 解 {r.get('objective')} 下界 {r.get('bound')} ノード {r.get('nodes')} RSS {d['max_rss_mb']} 発火 {fired}")

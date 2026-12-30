import json,re,sys
S="/tmp/claude-0/s/884656959386/scratchpad/"
for p in sys.argv[1:]:
    try: d,q=[json.loads(open(S+f"s58/{p}.{a}.out").read().splitlines()[-1]) for a in "dp"]
    except Exception as e: print("異常",p,e); continue
    L=open(S+f"s58/{p}.p.log").read(); w=re.findall(r"(\d+) extended LPs, work (\S+) of (\S+),.*by the cuts (\d+)",L); r=re.findall(r"whole LP.*?: (Some|None).*?, (\S+)s, work (\S+)",L)
    bad="  **目的値違い**" if d['status']==q['status']=='optimal' and abs(d['objective']-q['objective'])>2e-4*max(1,abs(d['objective'])) else ""
    print(f"{p:18s} 節 {d['nodes']}/{q['nodes']} 秒 {d['time']:.1f}/{q['time']:.1f} 下界 {d['bound']:.7g}/{q['bound']:.7g} 根 {r} 木 {w[-1] if w else '-'}{bad}")

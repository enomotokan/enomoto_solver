import json,glob,statistics as st,sys
for f in sorted(glob.glob(sys.argv[1] if len(sys.argv)>1 else 'res_root_*.jsonl')):
    for l in open(f):
        d=json.loads(l); v=[x for x in d.get("dive",[]) if x[5] is not None]; md=lambda k:st.median(x[k] for x in v)*1e3 if v else float('nan')
        print(f'{d["problem"][:20]:20s} {d["mode"]:4s} io={int(d["io"])} LP {d["lp"]:.6g} 単体 {d["t_simplex"]:.2f} IPM {d["t_ipm"]:.2f} | {d["end"]} {d["master_value"]:.6g} 周 {d["rounds"]} 式 {d["cuts"]}→{d["rows_end"]} 親 {d["t_master"]:.2f} 部品 {d["t_sub"]:.2f} θ下限 {d["t_theta_low"]:.2f} 壁 {d["wall"]:.1f} bad {d["bad"]} | 潜り {len(v)} 段 元 {md(0):.2f} 親だけ {md(2):.2f} 式も {md(4):.2f} ms 反復 {md(1)/1e3:.0f}/{md(3)/1e3:.0f}')

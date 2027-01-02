"""捨てた閉じた印の帯の幅: python3 band.py。診断のログ (KNOWCLOSE closed: kept false) の lim - u を、max(1,|暫定解|) で割って 1e-9 と比べる"""
import glob,gzip,json,os
for f in sorted(glob.glob('logs/*.log.gz')):
    try: t=gzip.open(f,'rt').read()
    except Exception: continue
    for l in t.splitlines():
        if not l.startswith('KNOWCLOSE closed: '): continue
        d=json.loads(l[18:].replace('NaN','null').replace('inf','null'))
        if d['kept']: continue
        z=d['inc'] if d['inc'] is not None else d['shared']
        w=d['lim']-d['u'] if d['lim'] is not None else None
        print(os.path.basename(f)[:46].ljust(46),'t',d['t'],'z',z,'z_L',d['lcg_best'],'帯',w and '%.2e'%w,'帯/|z|',w and z and '%.2e'%(w/max(1,abs(z))),'刻み',d['step'],d['lat'],'gap',d['rel_gap'])

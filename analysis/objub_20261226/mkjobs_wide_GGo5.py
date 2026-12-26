"""OBJUB の広さの計測 (GGo5) の割り当てを作る。

使い方: python3 mkjobs_wide_GGo5.py <集まり p58|bp> <T 1|4> <文字 例 kcpnov> <札の頭 例 r1> [種 例 1 or 2,3] [問題をカンマ区切りで絞る]
既定と札つきを交互の順に並べ、直列で回す前提。300 秒。
"""
import json, sys
from pathlib import Path

D = Path(__file__).resolve().parent
P58 = ['drayage-100-23', 'drayage-25-23', 'exp-1-500-5-5', 'h80x6320d', 'hypothyroid-k1', 'mc11', 'mzzv42z',
       'neos-3083819-nubu', 'neos-827175', 'neos-860300', 'neos-911970', 'neos-960392', 'neos17', 'neos8', 'ns1116954',
       'nu25-pr12', 'p200x1188c', 'physiciansched6-2', 'roll3000', 'sp150x300d', 'swath1', 'gen-ip002', 'gen-ip054', 'pk1',
       'gr4x6', 'markshare_4_0', 'mas74', 'mas76', 'neos5', 'p0201', 'misc07', 'flugpl', 'dcmulti', 'gt2', 'khb05250', 'qnet1',
       'rout', '10teams', 'air03', 'blend2', 'fiber', 'noswot', 'qiu', '30n20b8', 'binkar10_1', 'eil33-2', 'nw04',
       'assign1-5-8', 'beavma', 'blp-ar98', 'ran14x18-disj-8', 'supportcase26', 'timtab1', 'bppc4-08', 'cvs16r128-89',
       'mik-250-20-75-4', 'neos-1456979', 'graph20-20-1rand']
# boundpre の数えで上限 U により 1 割以上縮んだ 15 問のうち、OBJUB で未計測かつ P58 の外のもの
# (turia・waihi・neos-631710・comp07-2idx・30n20b8 は計測済み、neos8・blend2・timtab1・mzzv42z は P58 に入る)
BP = ['mushroom-best', 'neos-5093327-huahum', 'neos-3216931-puriri', 'irish-electricity', 'csched007', 'co-100']

def main():
    grp, T, let, pre = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    seeds = [int(s) for s in (sys.argv[5] if len(sys.argv) > 5 else '1').split(',')]
    ps = {'p58': P58, 'bp': BP}[grp]
    if len(sys.argv) > 6:
        ps = [p for p in ps if p in sys.argv[6].split(',')]
    J = []
    for s in seeds:
        for i, p in enumerate(ps):
            arms = [(f'{pre}def_{T}T', {}), (f'{pre}{let}_{T}T', {'ENOMOTO_MIP_OBJUB': let})]
            if (i + s) % 2:
                arms.reverse()
            for t, e in arms:
                J.append([p, 'ours', s, 300, t, dict(e, THREADS=T)])
    out = D / f'jobs_{grp}_t{T}_s{"".join(map(str, seeds))}_{pre}_GGo5.json'
    json.dump(J, open(out, 'w'), indent=0)
    print(out, len(J))

main()

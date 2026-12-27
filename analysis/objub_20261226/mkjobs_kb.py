"""P58 の外の kcno の計測の割り当て: 不明の問題の長めの下調べ (kunk)、192 問の 4T の下調べ (kscan4)、300 秒の比べ (kb)。"""
import json,re
from pathlib import Path
D=Path(__file__).resolve().parent
K={'ENOMOTO_MIP_OBJUB':'kcno'}
A=json.load(open(D.parent/'rel240e_20261218'/'problems.json'))['all']
tune={'csched008','neos-4413714-turia','neos-4532248-waihi','neos-631710','30n20b8','comp07-2idx','physiciansched3-3'}
m=re.search(r'P58\s*=\s*(.*?)(?:\n\n|\n(?=[A-Za-z#]))',(D/'mkjobs_wide_GGo5.py').read_text(),re.S)
P58=set(re.findall(r"[A-Za-z0-9][\w.+-]*",m[1]))
I192=[p for p in A if p not in P58 and p not in tune]
unk='neos-3402454-bohle neos-5114902-kasavu ns1760995 roi5alpha10n8 square47 neos-4260495-otere'.split()
json.dump([[p,1,400,'k1un_1t',K] for p in unk],open(D/'jobs_kunk.json','w'))
json.dump([[p,1,40,'k4sc_4t',{**K,'THREADS':'4'}] for p in I192],open(D/'jobs_kscan4.json','w'))
# 先頭 5 問が 192 問、続きが手元のほか、最後の 3 問が前に働いた (kcno では目的が列 1 本にならない) 問題。csched008・turia・waihi は GGo5
P='''fiball swath3 dano3_3 dano3_5 var-smallemery-m6j6
neos-4359986-taipa supportcase20 swath2 rentacar opt1217 ns2071214 newdano bienst1 bienst2 danoint bppc8-09
neos-1605061 neos-4322846-ryton neos-4391920-timok neos-5178119-nalagi neos-5193246-nerang
neos-3116779-oban b-ball bppc8-02 rlp1 misc04inf dell
neos-631710 30n20b8 comp07-2idx'''.split()
J=[]
for T,s in((4,1),(1,1),(4,2)):
    for i,p in enumerate(P):
        arms=[(f'kbdef_{T}T',{}),(f'kbkcno_{T}T',K)]
        if (i+s)%2: arms.reverse()
        for t,e in arms: J.append([p,s,300,t,{**e,'THREADS':str(T)}])
json.dump(J,open(D/'jobs_kb.json','w'))
print(len(unk),len(I192),len(P),len(J))

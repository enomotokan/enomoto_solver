"""判定用の 60 問の抽選 (測る前に 1 回だけ。種 20270102)。240 問から、P58 と、候補の手の記録に名が出た問題 (選びに使った数字を持つ) を除く。"""
import json,random,re,os
R='/home/user/enomoto_solver/analysis/'
A=json.load(open(R+'rel240e_prep_20261214/problems.json'))['all'];P=set(json.load(open(R+'lcggain_20261208/p58.json')))
SRC=['cutpred_20261223','finclean_20261209','viagg_20261226','pathcut_20261225','opt1217_20261228','sblpp_20261223','cwrefit_20261210','highsonly6_20261228','proofprop_20261123','commgap_20261228','infeas_20261224']
T=' '.join(open(f'{R}{s}/README.md').read() for s in SRC)
named={p for p in A if re.search(r'(?<![\w-])'+re.escape(p)+r'(?![\w-])',T)}
pool=sorted(set(A)-P-named);h=sorted(random.Random(20270102).sample(pool,60))
json.dump(dict(hold60=h,tune=sorted((set(A)|P)-set(h)),pool=len(pool),named=sorted(named-P)),open('sets.json','w'),indent=0,ensure_ascii=False)
print(len(A),len(P&set(A)),len(named-P),len(pool),len((set(A)|P)-set(h)));print(h)

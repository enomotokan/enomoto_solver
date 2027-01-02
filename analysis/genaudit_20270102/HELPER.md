# 手伝いの台の手順 (DUALAGG・PAIRROW の秒)

試作の正しさの検査は済み。測るのは秒だけ。線は README の 0 節 (後から動かさない)。台ごとに組を 1 つ。**台ではほかの計算・ビルド・push を同時にしない。**

```
git fetch origin ccr-1beed81b-ex0uhq && git checkout ccr-1beed81b-ex0uhq && git merge --ff-only FETCH_HEAD
bash scripts/build_checked.sh          # highspy は 1.16.1
mkdir -p .miplib_cache                 # 問題の MPS を <問題>.mps で置く
cd analysis/genaudit_20270102
python3 race.py <出力> <スレッド> 300 3 <問題,…> <腕> <腕>     # 直列・交互・再開できる
python3 racesum.py <出力>
```

| 組 | 出力 | 腕 | 問題 |
|---|---|---|---|
| A4 | race_a4.jsonl (4 スレッド) | `def: da:ENOMOTO_MIP_DUALAGG=1` | 下の A |
| A1 | race_a1.jsonl (1 スレッド) | 同じ | 下の A |
| C4 | race_c4.jsonl (4 スレッド) | `def: pr:ENOMOTO_MIP_PAIRROW=1g` | 下の C |
| C1 | race_c1.jsonl (1 スレッド) | 同じ | 下の C |
| P4・P1 | race_p4.jsonl・race_p1.jsonl | `def: def2: da:ENOMOTO_MIP_DUALAGG=1 pr:ENOMOTO_MIP_PAIRROW=1g` | P58 (`../tickscan_20261224/p58.json`)。def2 は対照 |

- **A**: qnet1_o,blend2,neos-3610051-istra,seymour,seymour1,unitcal_7,opm2-z6-s1,opm2-z7-s8,opm2-z8-s0,mcsched,neos-3656078-kumeu,momentum1,lectsched-5-obj,30_70_45_05_100,30_70_45_095_98,neos-1122047,gmu-35-40,gmu-35-50,neos-4333596-skien,neos-4954672-berkel
- **C**: neos-686190,piperout-08,piperout-27,lectsched-5-obj,radiationm18-12-05,neos-3696678-lyvia,neos16,rocI-4-11,mzzv11,traininstance2,traininstance6,neos-4338804-snowy,neos-3656078-kumeu,supportcase33,neos-2746589-doon,gus-sch

誤答が 1 つでも出たら止めて知らせる。結果の jsonl は 2 時間以内ごとに commit して push。

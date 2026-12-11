#!/bin/bash
# 1 節: 改善解を出した部品の記録。13 問 × {4 ワーカー 種 1〜3, 8 ワーカー 種 1, 1 ワーカー 種 1} × 60 秒 → res1.jsonl
# 途中から再開できる (one.py が済んだ行を飛ばす)
cd "$(dirname "$0")"
P="comp07-2idx comp21-2idx splice1k1 supportcase6 neos-662469 nursesched-medium-hint03 square47 cryptanalysiskb128n5obj16 highschool1-aigio mzzv11 wachplan 30n20b8 proteindesign122trx11p8"
for s in 1 2 3; do for p in $P; do python one.py res1.jsonl $p 4 $s 60 def; done; done
for w in 8 1; do for p in $P; do python one.py res1.jsonl $p $w 1 60 def; done; done

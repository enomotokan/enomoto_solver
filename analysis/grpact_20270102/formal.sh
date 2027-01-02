#!/bin/bash
# 6 節の秒の測りを順に (直列)。版は GRPV。途中で止めても、もう一度呼べば済んだ走を飛ばして続く
cd "$(dirname "$0")"; export GRPV=/home/user/grp/v4; G=GRPACT:bmrc
python3 run.py t4_hit.jsonl 300 4 1 "def=,g=$G" s1,s2,s3 t32.txt
python3 run.py t1_hit.jsonl 300 1 1 "def=,g=$G" s1,s2,s3 t32.txt
python3 run.py t4_hit.jsonl 300 4 1 "def=,g=$G" s1,s2,s3 t9.txt
python3 run.py t1_hit.jsonl 300 1 1 "def=,g=$G" s1,s2,s3 t9.txt
python3 run.py t1_p58.jsonl 300 1 1 "def=,g=$G" q1,q2 p58.txt
python3 run.py t4_p58.jsonl 300 4 1 "def=,def2=,g=$G" q1,q2 p58.txt
echo FORMALDONE

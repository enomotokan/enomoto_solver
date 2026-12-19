#!/bin/bash
# SYMKEEP=cx の手間を削った版の粗い比べ (HEAD5 の依頼 3、2026-12-10)。リポジトリの根から: bash analysis/symkfast_20261210/coarse.sh
# 腕 (tags.json): def = 既定 (12-10 から ORBGRP=m が既定)、cx = SYMKEEP=cx。同じ (問題, 種) の 2 腕 × 1T・4T を続けて回す。
# 問題: symdef で群が変わった 11 問と、1T で cxm が 4% 以上負けた 7 問。種 1・2・3、60 秒。結果は res_coarse.jsonl (続きから回る)。
set -u
cd "$(dirname "$0")/../.."
export OUT=res_coarse.jsonl
P="graph20-20-1rand mas74 mas76 neos-827175 neos-960392 noswot ns1116954 ns1208400 p0201 qiu wachplan 10teams gr4x6 sp150x300d neos8 hypothyroid-k1 exp-1-500-5-5 swath1"
a=()
for s in 1 2 3; do for p in $P; do for th in 1 4; do for t in def cx; do a+=("$p:$th:$s:$t"); done; done; done; done
TL=60 python3 analysis/symkfast_20261210/run.py "${a[@]}"

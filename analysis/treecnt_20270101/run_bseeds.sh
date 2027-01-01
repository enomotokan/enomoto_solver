#!/bin/bash
# B の種 2・3 (README の追記の 16 問)。続きから回る
cd "$(dirname "$0")"
P="neos-5107597-kakapo lotsize mas76 noswot qiu roll3000 mas74 neos5 pk1 timtab1 eil33-2 mik-250-20-75-4 supportcase26 50v-10 blp-ic98 leo1"
for s in ${1:-2 3}; do for a in def x2 x4; do python3 run_b.py ${a}_s$s 300 $P; done; done

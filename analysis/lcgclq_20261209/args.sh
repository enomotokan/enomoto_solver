# P58 (analysis/bigbound_20261207/runp58.cmd) と lcgproof の 19 問 (analysis/lcgproof_20261207/picked.json) × 1T × 種 1 × A・Aq。TL=60 で run_t.py に渡す。
for p in $( (tr ' ' '\n' < ../bigbound_20261207/runp58.cmd | cut -d: -f1; python3 -c "import json;[print(x['problem']) for x in json.load(open('../lcgproof_20261207/picked.json'))['picked']]") | sort -u); do
  for tag in A Aq; do echo "$p:1:1:$tag"; done
done

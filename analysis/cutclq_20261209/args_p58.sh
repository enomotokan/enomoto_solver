# P58 (analysis/bigbound_20261207/runp58.cmd の問題) × スレッド ${TH:-1} × 種 ${SEEDS:-1} × def・cq。TL=60 で run_t.py に渡す。
for p in $(tr ' ' '\n' < ../bigbound_20261207/runp58.cmd | cut -d: -f1 | sort -u); do
  for th in ${TH:-1}; do for s in ${SEEDS:-1}; do for tag in def cq; do echo "$p:$th:$s:$tag"; done; done; done
done

# ecn (先に足した組もプロービングの組の上限に数える) を 23 問で比べる — 別の台への引き渡し

腕: `in` = いまの既定 (`ENOMOTO_MIP_PAIRROW=1`)、`ecn` = `ENOMOTO_MIP_PAIRROW=ecn`。23 問 (`problems.txt`、P58 以外で PAIRROW が当てはまる問題)、1T・4T × 種 1〜3、300 秒。
1T・4T とも 138 走で、長くて 11.5 時間ずつ。

**`ecn` は先端の src には入っていない** (先端に `ENOMOTO_MIP_PAIRROW=ecn` を渡しても別の意味になる)。次の差分を当てた版で、両方の腕を回すこと。

```
cd /home/user/enomoto_solver
git worktree add --detach /home/user/es_ecn 4035ff2f7fae301c54de67dfc44b7f8f9aa34601
cd /home/user/es_ecn
git apply ../enomoto_solver/analysis/pairrow_20261225/ecn23/pairdiag.patch   # ecn などの診断の腕。既定の動きは変えない
git apply ../enomoto_solver/analysis/pairrow_20261225/ecn23/samec.patch      # SUBFIX の同じ段の繰り返しの直し (時間切れまで回る走りを除く)
cargo build --release
cp target/release/lib_core.so python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
cd /home/user/enomoto_solver/analysis/pairrow_20261225
python3 run_ab.py ecn23/jobs_ecn_t1.json res_ecn_t1.jsonl /home/user/es_ecn   # 1 本ずつ直列。止まっても同じ命令で続きから回る
python3 run_ab.py ecn23/jobs_ecn_t4.json res_ecn_t4.jsonl /home/user/es_ecn
python3 summ.py 1 in ecn; python3 summ.py 4 in ecn                             # 比は ecn ÷ in
```

- so の名前の `cpython-313` はその台の Python に合わせる。1T と 4T を別の台に分けてよいが、同じ (問題, 種) の 2 腕は同じ台で続けて回す (並びはそうしてある)。
- 計測中はその台でビルド・cargo test・push をしない。
- `ecn` が入と違う道筋になるのは、プロービングの組が上限に届く問題だけ。1T で状態・ノード数・目的値が同じ問題は、`summ.py` の「同じ道筋 = 1」の行で見る。
- 出力は `res_ecn_t{1,4}.jsonl` と `logs/{in,ecn}{1,4}_*`。

## 前処理が違う問題だけに縮める (2026-12-25、SWEEP-CUTS)
`precount.py` で、最初のプロービングの直後の組・行・列の書き出し (`ENOMOTO_DEBUG_PAIRDUMP`) と、根の LP までの PAIRROW・PRELCG の行を 2 腕で比べた (`precount.jsonl`、種 1。違った 5 問は種 2・3 も同じ結果)。
- 4T で違うのは 23 問のうち 5 問: neos-3209519-ruhr・ns2071214・satellites2-60-fs・swath2・swath3。1T で違うのは 3 問 (neos-3209519-ruhr・ns2071214・swath3)。
- 残り (4T 18 問・1T 20 問) は書き出しもログの行も同じで、`ecn` は効いていない。
- 4T はプロービングを塊に分け、上限も足した組の数も塊ごとに数えるので、swath2・satellites2-60-fs は 4T だけで上限に届く。1T の数えだけでは 4T の分は決められない。
- 本走りは `jobs_ecn_t4_diff.json` (30 走) と `jobs_ecn_t1_diff.json` (18 走)。再スタートの後の前処理は、この数えでは見ていない。

`python3 ecn23/all23.py <1|4>` が、縮めた走りから 23 問全体の比を出す。4T の 30 走は `res_ecn_t4.jsonl` に全部ある。1T は途中。

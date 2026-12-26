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

`python3 ecn23/all23.py <1|4>` が、縮めた走りから 23 問全体の比を出す。
## 結果 (2026-12-25、SWEEP-CUTS)
比は ecn ÷ 入 (1 より小さいと ecn が速い)、(秒 + 10)、300 秒、種 1〜3。台は 4 芯、直列。目的値の食い違いはなし。

| スレッド | 違う問題だけ | 23 問全体 (前処理が同じ問題 = 1) | 解けた走り 入 → ecn |
|---|---|---|---|
| 4T | 5 問 0.848 [0.747, 0.959] | 0.965 [0.924, 1.000] | 15 走中 8 → 8 |
| 1T | 3 問 1.088 [1.000, 1.287] | 1.011 [1.000, 1.033] | 9 走中 1 → 0 |

| 問題 | 4T 種 1・2・3 | 1T 種 1・2・3 |
|---|---|---|
| neos-3209519-ruhr | 0.94・0.50・1.13 | 全部時間切れ |
| ns2071214 | 全部時間切れ | 全部時間切れ |
| satellites2-60-fs | 全部時間切れ | 前処理が同じ |
| swath2 | 1.08・0.66・0.69 | 前処理が同じ |
| swath3 | 1.14・0.50・0.57 | 時間切れ・2.13 (入 135.3 秒、ecn 時間切れ)・時間切れ |

- 4T と 1T で向きが逆で、ecn が入より良いとは言えない。4T は入どうしでも道筋が変わるのに、その揺れを測る入どうしの走りはしていない。区間は問題の引き直しだけなので、その揺れを十分には含まない。
- 1T の比は swath3 種 2 の 1 走だけで決まっている (ほかの 8 組は両方とも時間切れ)。上の README の swath3 の種 9〜16 (別の版) では ecn が良い側 (片方だけ解けた種 3 対 0) だったので、向きは種しだい。
- 23 問全体の値は「書き出しと根の LP までのログが同じなら、その後も同じ」という仮定による。種 1 で比べたもので、再スタートの後の前処理は見ておらず、省いた問題の状態・ノード数の一致も確かめていない。

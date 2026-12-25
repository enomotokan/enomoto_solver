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

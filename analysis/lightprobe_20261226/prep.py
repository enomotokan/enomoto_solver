"""前処理の途中の問題 (MPS) を light の入力に直して回し、light.jsonl に 1 行足す。python3 prep.py 置き場所 light の実行ファイル 秒 問題..."""
import json, re, subprocess, sys
from pathlib import Path
import highspy, numpy as np
D = Path(sys.argv[1]); EXE = sys.argv[2]; TL = sys.argv[3]
for p in sys.argv[4:]:
    f = D / f"{p}.pre_0.mps"
    if not f.exists(): print(p, "書き出しなし", flush=True); continue
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); lp = h.getLp(); A = lp.a_matrix_; n, m = lp.num_col_, lp.num_row_
    st, ix, va = map(np.array, (A.start_, A.index_, A.value_)); cc = np.repeat(np.arange(n), np.diff(st)); o = np.lexsort((cc, ix)); C, V = cc[o], va[o]; S = np.searchsorted(ix[o], np.arange(m + 1))
    # 列の番号は前処理の列の番号 (C<番号>) のまま
    nm = [int(x[1:]) for x in lp.col_names_]; assert nm == list(range(n)), "列の順"
    t = D / f"{p}.txt"; g = lambda x: repr(max(-1e20, min(1e20, float(x)))); I = [int(x) == 1 for x in lp.integrality_] if len(lp.integrality_) else [0] * n
    with open(t, "w") as w:
        w.write(f"{n} {m} {len(C)}\n"); w.writelines(f"{int(I[j])} {g(lp.col_lower_[j])} {g(lp.col_upper_[j])}\n" for j in range(n)) if n < 2000 else w.writelines(f"{int(i)} {g(a)} {g(b)}\n" for i, a, b in zip(I, lp.col_lower_, lp.col_upper_))
        for i, (a, b) in enumerate(zip(lp.row_lower_, lp.row_upper_)): w.write(f"{g(a)} {g(b)} {S[i + 1] - S[i]} " + " ".join(f"{j} {float(x)!r}" for j, x in zip(C[S[i]:S[i + 1]], V[S[i]:S[i + 1]])) + "\n")
    r = subprocess.run([EXE, str(t), str(D / f"{p}.edges"), TL], capture_output=True, text=True); t.unlink()
    if r.returncode or not r.stdout.strip(): print(p, "失敗", r.returncode, r.stderr[-200:], flush=True); continue
    d = {"p": p, **json.loads(r.stdout)}
    # 実物のプロービングのログ: [調べた列, 候補, 固定, 締め, 組, 同値, 含意, 秒, 手間]
    L = (D / f"{p}.log").read_text(errors="replace"); d["real"] = [[int(a) for a in q[:3]] + [int(q[3]), int(q[4]), int(q[5]), int(q[6]), float(q[7]), float(q[8])] for q in re.findall(r"PRELCG P: probing by the LCG engine: (\d+) of (\d+) binaries probed \(\d+ passes\), (\d+) fixed, (\d+) bounds tightened, (\d+) pairs, (\d+) equivalences, (\d+) implied bounds \(([\d.]+)s, ticks ([\d.e+]+)\)", L)]
    with open(Path(__file__).with_name("light.jsonl"), "a") as w: w.write(json.dumps(d) + "\n")
    print(p, json.dumps(d)[:1800], flush=True)

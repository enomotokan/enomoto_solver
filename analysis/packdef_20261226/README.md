# PACKCNT だけ・PACKALNS だけの既定化の伺いのための測り直し (2026-12-26)

HEAD5 の依頼。2 つを分けて伺うため、今の先端で既定 (`def`)・`ENOMOTO_MIP_PACKCNT=1` だけ (`cnt`)・`ENOMOTO_MIP_PACKALNS=1` だけ (`alns`) を比べる。

## 形の見つかる問題の数 (`det240.py`、`det240.jsonl`・`det_bp.jsonl`)

| 組 | 既定の検出 | PACKCNT |
|---|---|---|
| benchmark 240 問 | 24 | 32 |
| 240 問の外で手元にある 58 問 | 3 | 3 |
| 自作の箱詰め 60 問 | 32 | 60 (bp20 は行が読めず、前の版の記録による) |

- markshare2・markshare_4_0 は検出まで進まずに解き終わるので行がない (形なしに数えた)。
- **訂正**: `analysis/packalns_20261225` の「形の見つかる実問題は 9 問」は、手元の 106 問の中だけの数。検出には詰める列の割合の下限がないので、
  PACKALNS は割合が 0.1% ほどの問題 (comp21-2idx など) でも ALNS の順を変える。「害なし」はその分を見ていない結論だった。
- **直し (PACKCNT を付けたときだけ)**: 最初の数え (`det240_v1.jsonl`) では nursesched-medium-hint03・nursesched-sprint02 の形が PACKCNT で消えていた。
  広げた読み方で形がなければ元の読み方で探し直す (`BinPack::detect_any`、試験 `binpack_counts_fall_back_to_plain_items`)。直した版では 2 問とも元と同じ形。

## 比べ (計測中)

`jobs.py` が一覧を作る。`cnt` は検出の結果が既定と同じ問題、`alns` は既定で形のない問題で道筋が同じはずなので、回さずに 1 と置く (`same.json`)。
1T 種 1 では、実問題の全部と自作の 4 問ずつを確かめに回す。1T は 2 本並べ、4T は直列。上限は実問題 300 秒・自作 60 秒。
`jobs_1t.json` → `jobs_4t.json` → `jobs_ext.json` (240 問で残る 26 問、種 1) の順。

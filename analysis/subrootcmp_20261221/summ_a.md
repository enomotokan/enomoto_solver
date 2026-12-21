## まとめ

問題 21、根の sub-MIP のうち、呼んだ時点で当方がまだ最適値を持っていなかったもの 70 本 (表の (済) は除く)。最適値を出した本数 (出した問題の数):

| 解き方 | 本数 | 問題の数 |
|---|---|---|
| 当方の sub-MIP の形 (再現) | 0 | 0 |
| HiGHS の solveSubMip の設定 | 11 | 6 |
| HiGHS 既定 30 秒 | 9 | 5 |
| 当方を外側の求解として 30 秒 | 4 | 4 |

| 問題 | 最適値の前の根の sub-MIP | osub | hsub | hfull | oout |
|---|---|---|---|---|---|
| bab2 | 4 | 0 | 0 | 0 | 0 |
| dano3_3 | 0 | 0 | 0 | 0 | 0 |
| dano3_5 | 4 | 0 | 0 | 0 | 0 |
| exp-1-500-5-5 | 0 | 0 | 0 | 0 | 0 |
| h80x6320d | 7 | 0 | 1 | 1 | 1 |
| mushroom-best | 6 | 0 | 1 | 1 | 1 |
| neos-1171448 | 3 | 0 | 2 | 0 | 1 |
| neos-2978193-inde | 0 | 0 | 0 | 0 | 0 |
| neos-3381206-awhea | 0 | 0 | 0 | 0 | 0 |
| neos-4413714-turia | 12 | 0 | 5 | 5 | 0 |
| neos-848589 | 4 | 0 | 0 | 0 | 0 |
| neos-860300 | 0 | 0 | 0 | 0 | 0 |
| neos-933966 | 5 | 0 | 1 | 1 | 0 |
| neos17 | 4 | 0 | 0 | 0 | 0 |
| neos5 | 2 | 0 | 0 | 0 | 0 |
| nursesched-medium-hint03 | 6 | 0 | 0 | 0 | 0 |
| p200x1188c | 0 | 0 | 0 | 0 | 0 |
| physiciansched6-2 | 1 | 0 | 0 | 0 | 0 |
| qnet1 | 5 | 0 | 1 | 1 | 1 |
| satellites2-60-fs | 5 | 0 | 0 | 0 | 0 |
| uccase9 | 2 | 0 | 0 | 0 | 0 |

## 問題ごと

osub = 当方の sub-MIP の形 (元の回の再現)、hsub = HiGHS の solveSubMip の設定、hfull = HiGHS の既定 (30 秒)、oout = 当方を外側の求解として (30 秒)。

### bab2 (最適 -356575.08609999996、gapsplit: 当方 600+ 秒 / HiGHS 600 秒)

HiGHS が最適値に届いた時刻: 既定 395.6s L@0、RENS 切 届かず、root reduced cost 切 届かず

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 166.4 | 75047/147912 | 500/63.6 | TimeLimit | - | inf (0, 30.1) | inf | - |  72865 free columns of 147912, status TimeLimit, nodes 0, objective None, bound  |
| 1 | 168.1 | 68192/147912 | 500/63.6 | Infeasible | - | inf (0, 6.5) | inf | - |  79720 free columns of 147912, status Infeasible, nodes 0, objective None, bound |
| 2 | 205.5 | 119081/147912 | 500/63.6 | NodeLimit | - | inf (1, 14.2) | inf | - |  28831 free columns of 147912, status NodeLimit, nodes 250, objective None, boun |
| 3 | 205.9 | 147545/147912 | 500/63.6 | Infeasible | - | inf (0, 0.4) | inf | - |  367 free columns of 147912, status Infeasible, nodes 0, objective None, bound i |

### dano3_3 (最適 576.3446330306424、gapsplit: 当方 103 秒 / HiGHS 67 秒)

HiGHS が最適値に届いた時刻: 既定 53.5s L@0、RENS 切 63.3s L@0、root reduced cost 切 56.2s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|

### dano3_5 (最適 576.9249159565579、gapsplit: 当方 567 秒 / HiGHS 261 秒)

HiGHS が最適値に届いた時刻: 既定 179.9s L@0、RENS 切 177.9s L@0、root reduced cost 切 264.0s T@141

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 82.0 | 59/115 | 500/24.3 | Infeasible | - | inf (1, 0.3) | inf | - |  2195 free columns of 13873, status Infeasible, nodes 0, objective None, bound i |
| 1 | 88.1 | 79/115 | 500/24.3 | TimeLimit | 578.136 | 578.648 (0, 30.6) | 578.648 | - |  13758 free columns of 13873, status TimeLimit, nodes 0, objective None, bound - |
| 2 | 94.2 | 79/115 | 500/23.7 | TimeLimit | 578.07 | 578.648 (0, 30.0) | 578.648 | - |  13758 free columns of 13873, status TimeLimit, nodes 0, objective None, bound - |
| 3 | 100.6 | 79/115 | 500/23.7 | TimeLimit | 578.136 | 578.648 (0, 30.1) | 578.648 | - |  13758 free columns of 13873, status TimeLimit, nodes 0, objective None, bound - |

### exp-1-500-5-5 (最適 65887.0、gapsplit: 当方 4 秒 / HiGHS 3 秒)

HiGHS が最適値に届いた時刻: 既定 1.5s L@0、RENS 切 2.5s L@0、root reduced cost 切 1.9s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 (済) | 5.1 | 150/250 | 500/596.1 | NodeLimit | 65887* | 65887* (1, 1.6) | 65887* | 65887* |  840 free columns of 990, status NodeLimit, nodes 50, objective Some(65887.0), b |

### h80x6320d (最適 6382.099048999851、gapsplit: 当方 38 秒 / HiGHS 22 秒)

HiGHS が最適値に届いた時刻: 既定 13.1s L@0、RENS 切 21.4s L@0、root reduced cost 切 14.5s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 12.6 | 3200/6320 | 500/591.1 | NodeLimit | 6395.79+ | 6382.1* (0, 30.0) | 6382.1* | 6382.1* |  9361 free columns of 12640, status NodeLimit, nodes 153, objective Some(12273.7 |
| 1 | 13.5 | 5945/6320 | 500/586.1 | NodeLimit | 6383.87+ | 6383.87+ (27, 1.7) | 6383.87+ | 6383.87+ |  619 free columns of 12640, status NodeLimit, nodes 169, objective Some(6395.422 |
| 2 | 16.7 | 5583/6320 | 500/585.2 | NodeLimit | 6387.87+ | 6382.87+ (0, 30.0) | 6382.87+ | 6382.87+ |  6978 free columns of 12640, status NodeLimit, nodes 52, objective Some(6387.870 |
| 3 | 16.8 | 5792/6320 | 500/582.0 | Infeasible | - | 9041.86 (1, 0.3) | 9041.86 | - |  6769 free columns of 12640, status Infeasible, nodes 0, objective None, bound i |
| 4 | 16.8 | 6320/6320 | 500/582.0 | Infeasible | - | inf (0, 0.0) | inf | - |  6241 free columns of 12640, status Infeasible, nodes 0, objective None, bound i |
| 5 | 16.8 | 6320/6320 | 500/582.0 | Infeasible | - | inf (0, 0.0) | inf | - |  6241 free columns of 12640, status Infeasible, nodes 0, objective None, bound i |
| 6 | 19.1 | 6145/6320 | 500/582.0 | NodeLimit | 6382.87+ | 6382.87+ (13, 3.6) | 6382.87+ | 6382.87+ |  6416 free columns of 12640, status NodeLimit, nodes 193, objective Some(6382.87 |

### mushroom-best (最適 0.05533376123234844、gapsplit: 当方 489 秒 / HiGHS 177 秒)

HiGHS が最適値に届いた時刻: 既定 9.1s L@0、RENS 切 11.3s L@0、root reduced cost 切 11.7s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 13.5 | 8258/8355 | 500/6.0 | NodeLimit | 0.0632349+ | 0.0553338* (200, 3.0) | 0.0553338* | 0.0553338* |  210 free columns of 8468, status NodeLimit, nodes 143, objective Some(0.0632220 |
| 1 | 14.1 | 8173/8355 | 500/6.0 | Optimal | 0.0947978 | 0.0869031 (1, 0.3) | 0.0869031 | - |  295 free columns of 8468, status Optimal, nodes 0, objective Some(0.09479781771 |
| 2 | 14.1 | 8317/8355 | 500/6.0 | Infeasible | - | 0.0869095 (1, 0.1) | 0.0869095 | - |  151 free columns of 8468, status Infeasible, nodes 0, objective None, bound inf |
| 3 | 14.3 | 8294/8355 | 500/6.0 | Infeasible | - | inf (1, 0.1) | inf | - |  174 free columns of 8468, status Infeasible, nodes 0, objective None, bound inf |
| 4 | 14.4 | 8326/8355 | 500/6.0 | Infeasible | - | inf (0, 0.1) | inf | - |  142 free columns of 8468, status Infeasible, nodes 0, objective None, bound inf |
| 5 | 14.5 | 8324/8355 | 500/6.0 | Infeasible | - | inf (0, 0.1) | inf | - |  144 free columns of 8468, status Infeasible, nodes 0, objective None, bound inf |
| 6 (済) | 15.0 | 8311/8355 | 500/6.0 | NodeLimit | 0.0553338* | 0.0553338* (200, 0.6) | 0.0553338* | 0.0553338* |  157 free columns of 8468, status NodeLimit, nodes 175, objective Some(0.0553337 |

### neos-1171448 (最適 -309.0、gapsplit: 当方 41 秒 / HiGHS 29 秒)

HiGHS が最適値に届いた時刻: 既定 29.1s L@0、RENS 切 32.5s L@0、root reduced cost 切 33.3s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 15.4 | 1487/2457 | 500/112.8 | NodeLimit | -308+ | -309* (1, 28.8) | -304 | - |  3427 free columns of 4914, status NodeLimit, nodes 56, objective Some(-271.0000 |
| 1 | 16.0 | 2280/2457 | 500/112.8 | NodeLimit | -243 | -307.5+ (200, 2.3) | -308+ | -308+ |  2634 free columns of 4914, status NodeLimit, nodes 67, objective Some(-243.0),  |
| 2 | 18.0 | 1986/2457 | 500/112.8 | NodeLimit | -272 | -309* (101, 20.8) | -308.5+ | -309* |  2928 free columns of 4914, status NodeLimit, nodes 142, objective Some(-272.000 |

### neos-2978193-inde (最適 -2.3880616860000012、gapsplit: 当方 52 秒 / HiGHS 15 秒)

HiGHS が最適値に届いた時刻: 既定 2.2s L@0、RENS 切 3.7s L@0、root reduced cost 切 3.0s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 (済) | 5.3 | 42/64 | 500/595.5 | NodeLimit | -2.01929 | -2.38806* (58, 2.0) | -2.38806* | - |  20758 free columns of 20800, status NodeLimit, nodes 48, objective Some(-2.0192 |
| 1 (済) | 7.9 | 37/64 | 500/593.1 | NodeLimit | -2.11535 | -2.38806* (181, 5.9) | -2.38806* | - |  20763 free columns of 20800, status NodeLimit, nodes 52, objective Some(-2.1153 |
| 2 (済) | 8.0 | 64/64 | 500/590.6 | Infeasible | - | 11.0542 (1, 0.2) | 11.0542 | - |  20736 free columns of 20800, status Infeasible, nodes 0, objective None, bound  |

### neos-3381206-awhea (最適 452.9999999999999、gapsplit: 当方 5 秒 / HiGHS 4 秒)

HiGHS が最適値に届いた時刻: 既定 1.3s L@0、RENS 切 1.2s L@0、root reduced cost 切 1.4s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 (済) | 3.5 | 1431/2375 | 500/595.4 | Optimal | 453* | 453* (1, 0.4) | 453* | 453* |  944 free columns of 2375, status Optimal, nodes 0, objective Some(453.0), bound |

### neos-4413714-turia (最適 45.37016702、gapsplit: 当方 425 秒 / HiGHS 26 秒)

HiGHS が最適値に届いた時刻: 既定 25.7s L@0、RENS 切 30.6s L@0、root reduced cost 切 66.4s L@3743

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 4.6 | 187005/190201 | 500/6.0 | Infeasible | - | inf (0, 0.1) | inf | - |  3197 free columns of 190402, status Infeasible, nodes 0, objective None, bound  |
| 1 | 44.1 | 177198/190201 | 500/6.0 | TimeLimit | - | 45.3702* (1, 28.8) | 45.3702* | 81.51+ |  13004 free columns of 190402, status TimeLimit, nodes 36, objective Some(92.973 |
| 2 | 55.8 | 188283/190201 | 500/6.0 | NodeLimit | - | 45.3702* (1, 2.6) | 45.3702* | - |  1919 free columns of 190402, status NodeLimit, nodes 81, objective Some(92.9736 |
| 3 | 70.1 | 176574/190201 | 500/6.0 | TimeLimit | - | 45.3702* (1, 26.4) | 45.3702* | 84.4004+ |  13628 free columns of 190402, status TimeLimit, nodes 53, objective Some(91.596 |
| 4 | 70.5 | 181170/190201 | 500/6.0 | Infeasible | - | inf (0, 0.2) | inf | - |  9032 free columns of 190402, status Infeasible, nodes 0, objective None, bound  |
| 5 | 80.7 | 175086/190201 | 500/6.0 | TimeLimit | - | 45.9282+ (1, 2.4) | 45.9282+ | 89.6516+ |  15116 free columns of 190402, status TimeLimit, nodes 113, objective Some(68.89 |
| 6 | 5.1 | 187074/190201 | 500/6.0 | Infeasible | - | inf (0, 0.1) | inf | - |  3128 free columns of 190402, status Infeasible, nodes 0, objective None, bound  |
| 7 | 35.9 | 182198/190201 | 500/6.0 | TimeLimit | - | 45.835+ (0, 30.0) | 47.7155+ | 65.175+ |  8004 free columns of 190402, status TimeLimit, nodes 21, objective Some(56.6919 |
| 8 | 4.4 | 187695/190201 | 500/6.0 | Infeasible | - | inf (0, 0.1) | inf | - |  2507 free columns of 190402, status Infeasible, nodes 0, objective None, bound  |
| 9 | 25.7 | 184596/190201 | 500/6.0 | TimeLimit | - | 45.3702* (1, 22.2) | 45.3702* | - |  5606 free columns of 190402, status TimeLimit, nodes 29, objective Some(57.4469 |
| 10 | 37.7 | 184659/190201 | 500/6.0 | TimeLimit | - | 45.3702* (1, 8.3) | 45.3702* | 56.5051+ |  5543 free columns of 190402, status TimeLimit, nodes 50, objective Some(49.7296 |
| 11 | 4.9 | 187916/190201 | 500/6.0 | Infeasible | - | inf (0, 0.1) | inf | - |  2286 free columns of 190402, status Infeasible, nodes 0, objective None, bound  |

### neos-848589 (最適 2372.4073000000317、gapsplit: 当方 600+ 秒 / HiGHS 600 秒)

HiGHS が最適値に届いた時刻: 既定 294.8s L@0、RENS 切 届かず、root reduced cost 切 届かず

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 101.9 | 464/747 | 500/494.4 | TimeLimit | 3056.23+ | 2454.99+ (0, 30.2) | 2454.99+ | - |  550075 free columns of 550539, status TimeLimit, nodes 0, objective Some(584983 |
| 1 | 109.4 | 552/747 | 500/487.4 | TimeLimit | 2934.71+ | 2500.94+ (139, 28.2) | 2672.96+ | - |  549987 free columns of 550539, status TimeLimit, nodes 13, objective Some(6174. |
| 2 | 112.7 | 747/747 | 500/479.8 | Optimal | 1.11017e+07 | 1.11017e+07 (0, 1.1) | 1.11017e+07 | - |  549792 free columns of 550539, status Optimal, nodes 0, objective Some(11101747 |
| 3 | 119.4 | 498/747 | 500/476.6 | TimeLimit | 2589.39+ | 2449.42+ (16, 30.1) | 2506.07+ | - |  550041 free columns of 550539, status TimeLimit, nodes 0, objective None, bound |

### neos-860300 (最適 3201.0、gapsplit: 当方 26 秒 / HiGHS 16 秒)

HiGHS が最適値に届いた時刻: 既定 10.5s L@0、RENS 切 11.2s L@0、root reduced cost 切 9.5s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 (済) | 13.8 | 843/1384 | 500/315.8 | NodeLimit | - | 3201* (1, 8.2) | 3201* | - |  541 free columns of 1385, status NodeLimit, nodes 250, objective None, bound 2. |
| 1 (済) | 14.5 | 1212/1384 | 500/315.8 | NodeLimit | 3201* | 3201* (1, 0.2) | 3201* | - |  172 free columns of 1385, status NodeLimit, nodes 50, objective Some(3201.0), b |
| 2 (済) | 17.4 | 960/1384 | 500/315.8 | NodeLimit | - | 3201* (0, 3.3) | 3201* | - |  424 free columns of 1385, status NodeLimit, nodes 250, objective None, bound 2. |
| 3 (済) | 18.0 | 1234/1384 | 500/315.8 | NodeLimit | - | 3201* (1, 0.2) | 3201* | - |  150 free columns of 1385, status NodeLimit, nodes 34, objective Some(3201.0), b |
| 4 (済) | 18.1 | 1287/1384 | 500/315.8 | Infeasible | - | 3657 (1, 0.1) | 3657 | - |  97 free columns of 1385, status Infeasible, nodes 0, objective None, bound inf, |
| 5 (済) | 18.6 | 1234/1384 | 500/315.8 | NodeLimit | - | 3201* (1, 0.2) | 3201* | - |  150 free columns of 1385, status NodeLimit, nodes 34, objective Some(3201.0), b |

### neos-933966 (最適 317.99999999999994、gapsplit: 当方 116 秒 / HiGHS 20 秒)

HiGHS が最適値に届いた時刻: 既定 20.1s L@0、RENS 切 21.3s L@0、root reduced cost 切 20.9s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 28.1 | 25064/27982 | 500/57.3 | TimeLimit | 323+ | 318* (43, 12.3) | 318* | 324+ |  3718 free columns of 31762, status TimeLimit, nodes 175, objective Some(265144. |
| 1 | 34.8 | 26928/27982 | 500/57.3 | TimeLimit | 385+ | 1383+ (200, 15.7) | 3359+ | 1369+ |  1854 free columns of 31762, status TimeLimit, nodes 223, objective Some(3372.0) |
| 2 | 34.9 | 25381/27982 | 500/57.3 | Infeasible | - | 229245 (1, 0.8) | 229245 | - |  3401 free columns of 31762, status Infeasible, nodes 0, objective None, bound i |
| 3 | 35.0 | 27950/27982 | 500/57.3 | Optimal | 42328 | 42328 (1, 0.0) | 42328 | - |  832 free columns of 31762, status Optimal, nodes 0, objective Some(42328.0), bo |
| 4 | 40.5 | 26928/27982 | 500/57.3 | NodeLimit | 281143 | 1383+ (200, 15.3) | 3359+ | 2360+ |  1854 free columns of 31762, status NodeLimit, nodes 179, objective Some(302129. |

### neos17 (最適 0.15000257742257742、gapsplit: 当方 10 秒 / HiGHS 8 秒)

HiGHS が最適値に届いた時刻: 既定 2.1s L@0、RENS 切 6.1s L@302、root reduced cost 切 1.0s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 3.5 | 99/300 | 500/598.2 | NodeLimit | 0.173707+ | 0.171863+ (200, 12.5) | 0.171863+ | 0.171863+ |  412 free columns of 535, status NodeLimit, nodes 50, objective Some(0.173706763 |
| 1 | 4.2 | 99/300 | 500/596.5 | Optimal | 0.194409 | 0.183907 (200, 8.8) | 0.183907 | - |  361 free columns of 535, status Optimal, nodes 27, objective Some(0.19440940059 |
| 2 | 6.1 | 114/300 | 500/595.8 | NodeLimit | 0.164135+ | 0.159644+ (200, 7.9) | 0.159254+ | 0.159254+ |  397 free columns of 535, status NodeLimit, nodes 68, objective Some(0.170689620 |
| 3 | 6.1 | 211/300 | 500/593.9 | Optimal | 0.776994 | 0.755933 (33, 2.2) | 0.755933 | - |  300 free columns of 535, status Optimal, nodes 0, objective Some(0.776993676323 |

### neos5 (最適 14.999999999986423、gapsplit: 当方 153 秒 / HiGHS 105 秒)

HiGHS が最適値に届いた時刻: 既定 0.4s L@0、RENS 切 0.2s L@0、root reduced cost 切 0.3s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0.7 | 35/53 | 500/599.7 | NodeLimit | 15.5+ | 15.5+ (200, 0.2) | 15.5+ | 15.5+ |  28 free columns of 63, status NodeLimit, nodes 52, objective Some(15.5), bound  |
| 1 | 0.7 | 49/53 | 500/599.3 | Infeasible | - | 49 (0, 0.0) | 49 | - |  14 free columns of 63, status Infeasible, nodes 0, objective None, bound inf, 0 |

### nursesched-medium-hint03 (最適 177.0、gapsplit: 当方 600+ 秒 / HiGHS 600 秒)

HiGHS が最適値に届いた時刻: 既定 309.1s L@0、RENS 切 届かず、root reduced cost 切 届かず

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 177.1 | 17267/34248 | 500/49.8 | TimeLimit | - | 1063 (0, 30.0) | 1063 | 472+ |  16981 free columns of 34248, status TimeLimit, nodes 0, objective None, bound - |
| 1 | 177.6 | 29167/34248 | 500/49.8 | Infeasible | - | inf (0, 0.6) | inf | - |  5081 free columns of 34248, status Infeasible, nodes 0, objective None, bound i |
| 2 | 184.6 | 20682/34248 | 500/49.8 | TimeLimit | 526+ | 135+ (0, 30.0) | 135+ | 611+ |  13566 free columns of 34248, status TimeLimit, nodes 0, objective Some(526.0),  |
| 3 | 186.3 | 22361/34248 | 500/49.8 | Optimal | 10155 | 10155 (1, 2.4) | 10155 | - |  11887 free columns of 34248, status Optimal, nodes 0, objective Some(10155.0),  |
| 4 | 186.6 | 28194/34248 | 500/49.8 | Infeasible | - | inf (0, 0.2) | inf | - |  6054 free columns of 34248, status Infeasible, nodes 0, objective None, bound i |
| 5 | 187.1 | 32510/34248 | 500/49.8 | Optimal | 413+ | 413+ (1, 0.3) | 413+ | 413+ |  1738 free columns of 34248, status Optimal, nodes 0, objective Some(413.0), bou |

### p200x1188c (最適 15078.0、gapsplit: 当方 3 秒 / HiGHS 1 秒)

HiGHS が最適値に届いた時刻: 既定 0.3s L@0、RENS 切 0.3s L@0、root reduced cost 切 0.2s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 (済) | 1.2 | 1025/1188 | 500/599.0 | NodeLimit | 15078* | 15078* (1, 0.1) | 15078* | - |  1351 free columns of 2376, status NodeLimit, nodes 51, objective Some(15078.0), |
| 1 (済) | 1.2 | 1042/1188 | 500/598.8 | Optimal | 15078* | 15078* (1, 0.0) | 15078* | - |  1022 free columns of 2376, status Optimal, nodes 0, objective Some(15078.0), bo |
| 2 (済) | 1.4 | 1056/1188 | 500/598.7 | Optimal | 15531 | 15078* (1, 0.0) | 15078* | - |  1320 free columns of 2376, status Optimal, nodes 3, objective Some(15531.0), bo |
| 3 (済) | 1.4 | 1163/1188 | 500/598.5 | Optimal | 15078* | 15078* (1, 0.0) | 15078* | - |  1213 free columns of 2376, status Optimal, nodes 0, objective Some(15078.0), bo |
| 4 (済) | 1.4 | 1073/1188 | 500/598.5 | Infeasible | - | 527321 (1, 0.0) | 527321 | - |  1303 free columns of 2376, status Infeasible, nodes 0, objective None, bound in |
| 5 (済) | 1.4 | 1188/1188 | 500/598.5 | Infeasible | - | 740859 (1, 0.0) | 740859 | - |  1188 free columns of 2376, status Infeasible, nodes 0, objective None, bound in |
| 6 (済) | 1.4 | 1185/1188 | 500/598.5 | Infeasible | - | inf (1, 0.0) | inf | - |  1191 free columns of 2376, status Infeasible, nodes 0, objective None, bound in |
| 7 (済) | 1.5 | 1163/1188 | 500/598.5 | Optimal | 18649 | 15078* (1, 0.0) | 15078* | - |  1213 free columns of 2376, status Optimal, nodes 0, objective Some(18649.0), bo |

### physiciansched6-2 (最適 49324.0、gapsplit: 当方 22 秒 / HiGHS 13 秒)

HiGHS が最適値に届いた時刻: 既定 13.1s L@0、RENS 切 20.4s L@0、root reduced cost 切 13.4s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 15.3 | 3496/4329 | 500/139.8 | Optimal | 43561.5 | 43561.5 (1, 0.1) | 43561.5 | 43561.5 |  1286 free columns of 4782, status Optimal, nodes 0, objective Some(43561.5), bo |

### qnet1 (最適 16029.692680999984、gapsplit: 当方 3 秒 / HiGHS 1 秒)

HiGHS が最適値に届いた時刻: 既定 0.6s L@0、RENS 切 0.8s L@0、root reduced cost 切 0.7s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 3.0 | 721/1417 | 500/597.6 | NodeLimit | 16046.7+ | 16029.7* (1, 0.5) | 16029.7* | 16029.7* |  696 free columns of 1541, status NodeLimit, nodes 64, objective Some(17143.5002 |
| 1 | 3.1 | 1130/1417 | 500/597.0 | NodeLimit | 17096.7+ | 16790.7+ (1, 0.1) | 16790.7+ | 16790.7+ |  287 free columns of 1541, status NodeLimit, nodes 39, objective Some(16801.135) |
| 2 | 3.7 | 814/1417 | 500/596.8 | NodeLimit | 16170+ | 16126.4+ (1, 0.3) | 16126.4+ | 16126.4+ |  603 free columns of 1541, status NodeLimit, nodes 72, objective Some(16315.2570 |
| 3 | 3.7 | 974/1417 | 500/596.3 | Optimal | 25399.2 | 25399.2 (1, 0.0) | 25399.2 | - |  443 free columns of 1541, status Optimal, nodes 0, objective Some(25399.2481800 |
| 4 | 3.8 | 1306/1417 | 500/596.2 | Optimal | 16307.3+ | 16307.3+ (1, 0.0) | 16307.3+ | 16307.3+ |  111 free columns of 1541, status Optimal, nodes 17, objective Some(16307.274773 |

### satellites2-60-fs (最適 -19.00000000001132、gapsplit: 当方 600+ 秒 / HiGHS 227 秒)

HiGHS が最適値に届いた時刻: 既定 197.6s L@0、RENS 切 208.9s L@0、root reduced cost 切 199.6s L@0

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 104.7 | 21811/34324 | 500/24.5 | TimeLimit | - | -11+ (1, 9.2) | -11+ | 71+ |  13276 free columns of 35378, status TimeLimit, nodes 0, objective None, bound - |
| 1 | 104.8 | 32082/34324 | 500/24.5 | Infeasible | - | inf (0, 0.1) | inf | - |  3005 free columns of 35378, status Infeasible, nodes 0, objective None, bound i |
| 2 | 107.0 | 24582/34324 | 500/24.5 | Optimal | 18+ | 18+ (1, 14.7) | 18+ | 18+ |  10505 free columns of 35378, status Optimal, nodes 5, objective Some(18.0), bou |
| 3 | 107.1 | 31982/34324 | 500/24.5 | Infeasible | - | inf (0, 0.0) | inf | - |  3105 free columns of 35378, status Infeasible, nodes 0, objective None, bound i |
| 4 | 107.3 | 31961/34324 | 500/24.5 | Infeasible | - | 18 (1, 0.1) | 18 | - |  3126 free columns of 35378, status Infeasible, nodes 0, objective None, bound i |

### uccase9 (最適 11103.07306317、gapsplit: 当方 600+ 秒 / HiGHS 600 秒)

HiGHS が最適値に届いた時刻: 既定 310.1s L@0、RENS 切 届かず、root reduced cost 切 届かず

| # | 時刻 s | 固定/整数 | 上限 ノード/秒 | 当方の状態 | osub | hsub (ノード, 秒) | hfull | oout | sub-MIP の行 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 172.4 | 4480/7428 | 500/24.5 | TimeLimit | -3.78508e+06+ | -3.7903e+06+ (0, 30.0) | -3.7903e+06+ | -3.78455e+06+ |  18230 free columns of 22712, status TimeLimit, nodes 93, objective Some(-377873 |
| 1 | 186.4 | 6477/7428 | 500/24.5 | NodeLimit | -3.7902e+06+ | -3.79033e+06+ (50, 15.6) | -3.79033e+06+ | -3.79033e+06+ |  16233 free columns of 22712, status NodeLimit, nodes 119, objective Some(-37901 |


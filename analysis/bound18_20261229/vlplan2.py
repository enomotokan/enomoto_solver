"""手 A が当てはまるほかの問題の計測の並び (直列・交互。元と手 A を続けて走らせる): python3 vlplan2.py → 1 行 = スレッド 上限秒 引数
q: 等式 2 組 (`eq`)。net12 は 1T・4T × 種 1〜3、ほかは 4T・種 1 の当たり付け。l: 不等式だけ (`sl`)。d: 3 組以上だけ (`ed`)。差の出た問題だけ後で種と並べ替えを足す"""
def out(p, arm, v, th, s, tl):
    for a, e in (("org", ""), (arm, f"ENOMOTO_MIP_VALLINK={v}")): print(f"{th} {tl} {p}-{a}_s{s}|{p}|ours|{s}|{e}")
for s in (1, 2, 3):
    for th in (4, 1): out("net12", "q", "eq", th, s, 600)
for p in ("neos-5195221-niemur", "neos-3216931-puriri", "netdiversion", "neos-5049753-cuanza", "neos-5104907-jarama", "neos-5114902-kasavu", "highschool1-aigio"): out(p, "q", "eq", 4, 1, 300)
for p in ("neos8", "co-100", "neos-4738912-atrato", "physiciansched6-2", "physiciansched3-3"): out(p, "l", "sl", 4, 1, 300)
for p in ("brazil3", "academictimetablesmall"): out(p, "d", "ed", 4, 1, 300)

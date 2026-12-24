#!/usr/bin/env python3
"""同じ設定・同じ種を 4 回ずつ走らせたとき、根のカットの道筋が回どうしで揃うかを数える (SEPCLK の比べ、4T)。

使い方: python3 sum_rep4.py res_sepclk_rep4_JJTM.jsonl
  札は rep_<腕>_r<回>。腕は def (既定) と ab1 (FACEEFF2=ab + SEPCLK=pct)。
  log (analysis/dynparam_20261223/logs/<札>_<問題>_s<種>_t4_ours.log.gz) から、根の段の次の値を抜き出す。
  - 終わり: "cut loop done" の行 (足した本数、LP に残る本数、pool、目的値の前後)。再スタートの後のものも順に並べる
  - 下界: "cut loop done" の後の目的値 (相対 1e-9 で比べる)
  - 判断: カットの選び方の試しの判断 ("-> default/pool"、同点の行) と FACEEFF の判定 (本数と off/keep)
  - ラウンド: 各ラウンドの (本数, 候補の数, 目的値)
  4 回から作る 6 組の対のうち、値が一致する対の割合を出す。対ごとに、ラウンドの並びが頭から何ラウンド同じかも数える。
"""
import gzip, itertools, json, os, re, sys

LOGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dynparam_20261223", "logs")


def sig(tag, p, s):
    f = os.path.join(LOGS, f"{tag}_{p}_s{s}_t4_ours.log.gz")
    done, bound, dec, rounds = [], [], [], []
    for ln in gzip.open(f, "rt", errors="replace"):
        if ln.startswith("MIP: cut loop done:"):
            m = re.search(r"done: (\d+) cuts added, (\d+) in LP, pool (\d+) cuts .*obj (\S+) -> (\S+)", ln)
            if m:
                done.append((int(m[1]), int(m[2]), int(m[3])))
                bound.append(float(m[5]))
        elif "cut selection probe (" in ln and "->" in ln:
            m = re.search(r"default (\d+) cuts .*pool (\d+) cuts .*-> (\w+)", ln)
            dec.append(("probe", m[1], m[2], m[3]) if m else ("probe", ln.split("->")[-1].split()[0]))
        elif "cut selection probe: tie at" in ln:
            dec.append(("tie", ln.split("->")[-1].strip()))
        elif "FACEEFF:" in ln:
            m = re.search(r"cut round (\d+): FACEEFF: chosen from the face vertices (\d+) .*others (\d+) .*-> (.*)$", ln)
            dec.append(("fe", m[1], m[2], m[3], "off" if "off" in m[4] else "keep"))
        else:
            m = re.match(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+),.*obj (\S+)", ln)
            if m:
                rounds.append((int(m[1]), int(m[2]), int(m[3]), float(m[4])))
    return {"done": tuple(done), "bound": tuple(bound), "dec": tuple(dec), "rounds": tuple(rounds)}


def eq(k, a, b):
    if k in ("bound",):
        return len(a) == len(b) and all(abs(x - y) <= 1e-9 * max(1.0, abs(x)) for x, y in zip(a, b))
    if k == "rounds":
        return len(a) == len(b) and all(x[:3] == y[:3] and abs(x[3] - y[3]) <= 1e-9 * max(1.0, abs(x[3])) for x, y in zip(a, b))
    return a == b


def main(path):
    rows = [json.loads(l) for l in open(path)]
    res = {}
    for r in rows:
        if not re.match(r"r(?:ep|sync)_", r["tag"]):
            continue
        arm, rep = re.match(r"r(?:ep|sync)_(\w+?)_r(\d+)", r["tag"]).groups()
        res.setdefault((r["problem"], r["seed"], arm), []).append((int(rep), r))
    keys = ["first", "bound", "done", "dec", "rounds", "all"]
    tot = {}
    print("問題 種 腕: 一致した対の数 / 6 (first=最初の cut loop done、bound=終わりの下界の並び、done=本数の並び、dec=判断、rounds=ラウンド、all=全部)、秒")
    for (p, s, arm), v in sorted(res.items()):
        v.sort()
        if len(v) < 2:
            continue
        S = [sig(r["tag"], p, s) for _, r in v]
        for x in S:
            x["first"] = (x["done"][:1], x["bound"][:1])
        cnt = {}
        for k in keys:
            n = 0
            for a, b in itertools.combinations(S, 2):
                if k == "all":
                    ok = all(eq(kk, a[kk], b[kk]) for kk in ("bound", "done", "dec", "rounds"))
                elif k == "first":
                    ok = a["done"][:1] == b["done"][:1] and eq("bound", a["bound"][:1], b["bound"][:1])
                else:
                    ok = eq(k, a[k], b[k])
                n += ok
            cnt[k] = (n, len(S) * (len(S) - 1) // 2)
            t = tot.setdefault((arm, k), [0, 0]); t[0] += n; t[1] += cnt[k][1]
        pre = []
        for a, b in itertools.combinations(S, 2):
            n = 0
            for x, y in zip(a["rounds"], b["rounds"]):
                if not eq("rounds", (x,), (y,)):
                    break
                n += 1
            pre.append(n)
        nr = " ".join(str(len(x["rounds"])) for x in S)
        t = tot.setdefault((arm, "pre"), [0, 0]); t[0] += sum(pre); t[1] += sum(min(len(a["rounds"]), len(b["rounds"])) for a, b in itertools.combinations(S, 2))
        secs = " ".join(f"{min(r['result']['time'], r['tl']):.1f}" for _, r in v)
        print(f"  {p:20s} {s} {arm:4s}: " + "  ".join(f"{k} {cnt[k][0]}/{cnt[k][1]}" for k in keys) + f"  共通のラウンド {min(pre)}〜{max(pre)} (各回 {nr})  秒 {secs}")
    print("合計 (一致した対 / 対の数):")
    for arm in sorted({k[0] for k in tot}):
        print(f"  {arm:4s}: " + "  ".join(f"{k} {tot[(arm, k)][0]}/{tot[(arm, k)][1]} ({tot[(arm, k)][0] / tot[(arm, k)][1]:.2f})" for k in keys + ["pre"]))
    print("  (pre = 対ごとの共通のラウンドの数の合計 / 短い側のラウンドの数の合計)")


if __name__ == "__main__":
    main(sys.argv[1])

"""Check each number in the running text of note_src.rsm against the independent keys
(same setup as verify_tables.py). Each claim is listed with the text it checks.

Run: uv run --no-project --with duckdb python verify_text.py
"""
import os
import re

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ORDER = ["adj", "kirchhoff", "signless", "lap", "dist", "distlap", "distsign", "distnorm", "ecc",
         "yoon2", "yoon3", "nb", "nbl", "kblock_family", "non3cyc", "non4cyc"]
con = duckdb.connect()
con.execute("SET threads TO 2")
con.execute(f"""CREATE TABLE g AS SELECT k.*, kb.kblock_family_spectral_hash AS kbh, c.non3cyc_N, c.non3cyc_v1,
    c.non3cyc_v2, c.non3cyc_nilpotent, c.non4cyc_N, c.non4cyc_v1, c.non4cyc_v2, c.non4cyc_nilpotent
    FROM read_parquet('{HERE}/out/keys/*.parquet') k
    JOIN read_parquet('{HERE}/out/kblock/*.parquet') kb USING (graph6)
    JOIN read_parquet('{HERE}/out/noncyc/*.parquet') c USING (graph6)""")
assert con.execute("SELECT count(*), count(DISTINCT graph6) FROM g").fetchone() == (12293434, 12293434)

# Class key and "defined" condition of each matrix, from the independent keys.
KEY = {k: (k, "TRUE") for k in ["adj", "kirchhoff", "signless", "lap"]}
KEY.update({k: (k, "connected") for k in ["dist", "distlap", "distsign", "ecc"]})
KEY["distnorm"] = ("distnorm", "connected AND n >= 2")
KEY["yoon2"] = ("yoon2", "n > 2")
KEY["yoon3"] = ("yoon3", "n > 3")
KEY["nb"] = ("concat(nb, ':', m)", "m > 0")
KEY["nbl"] = ("concat(nbl, ':', m)", "m > 0")
KEY["kblock_family"] = ("kbh", "kbh IS NOT NULL")
KEY["non3cyc"] = ("concat(non3cyc_N, ':', non3cyc_v1, ':', non3cyc_v2)", "NOT non3cyc_nilpotent")
KEY["non4cyc"] = ("concat(non4cyc_N, ':', non4cyc_v1, ':', non4cyc_v2)", "NOT non4cyc_nilpotent")

cols = ", ".join(f"CASE WHEN {KEY[k][1]} THEN CAST({KEY[k][0]} AS VARCHAR) END AS {k}" for k in ORDER)
con.execute(f"CREATE TABLE cls AS SELECT graph6, n, m, connected, mindeg, {cols} FROM g")

q = lambda sql: con.execute(sql).fetchall()
one = lambda sql: con.execute(sql).fetchone()[0]
results = []


def claim(text, ok, value):
    results.append((ok, text, value))


def mates_n(k, where="TRUE"):
    return dict(q(f"""SELECT n, count(*) FROM (SELECT n, count(*) OVER (PARTITION BY n, {k}) c FROM cls
                      WHERE {where} AND {k} IS NOT NULL) WHERE c > 1 GROUP BY n"""))


def pairs(k, where):
    return {tuple(sorted(r[0])) for r in q(f"""SELECT list(graph6) FROM cls WHERE {where} AND {k} IS NOT NULL
               GROUP BY n, {k} HAVING count(*) > 1""")}


claim("12,293,434 graphs on at most ten vertices", one("SELECT count(*) FROM cls") == 12293434, one("SELECT count(*) FROM cls"))

at10 = sorted((mates_n(k).get(10, 0), k) for k in ORDER)[:5]
want = [(20, "yoon3"), (164, "yoon2"), (7556, "distnorm"), (26869, "lap"), (57356, "nbl")]
claim("n=10, fewest graphs with a mate: Yoon 3 (20), Yoon 2 (164), normalized distance Laplacian (7,556), "
      "normalized Laplacian (26,869), NBL (57,356)", at10 == want, at10)

md = "mindeg >= 2"
early = {k: sum(v for n, v in mates_n(k, md).items() if n <= 9) for k in ("nbl", "yoon2", "yoon3")}
claim("min degree >= 2: no NBL or Yoon mate on at most nine vertices", set(early.values()) == {0}, early)

P_nbl = pairs("nbl", md + " AND n = 10")
P_y2 = pairs("yoon2", md + " AND n = 10")
claim("min degree >= 2, n=10: 78 NBL pairs, 78 Yoon 2 pairs, the same pairs, all families of size 2",
      len(P_nbl) == 78 and P_nbl == P_y2 and all(len(p) == 2 for p in P_nbl), (len(P_nbl), len(P_y2), P_nbl == P_y2))
g156 = sorted({g for p in P_nbl for g in p})
gl = ",".join(f"'{g}'" for g in g156)
claim("all 156 graphs are connected", one(f"SELECT bool_and(connected) FROM cls WHERE graph6 IN ({gl})") and len(g156) == 156, len(g156))


def cospectral_pairs(k):
    rows = dict(q(f"SELECT graph6, {k} FROM cls WHERE graph6 IN ({gl})"))
    return sum(rows[a] is not None and rows[a] == rows[b] for a, b in P_nbl)


per = {k: cospectral_pairs(k) for k in ORDER}
claim("each of the 78 pairs is cospectral for A, L, Q, normalized L, NB, k-blocking",
      all(per[k] == 78 for k in ("adj", "kirchhoff", "signless", "lap", "nb", "kblock_family")), per)
dist5 = ("dist", "distlap", "distsign", "distnorm", "ecc")
rows = {r[0]: r[1:] for r in q(f"SELECT graph6, {', '.join(dist5)} FROM cls WHERE graph6 IN ({gl})")}
all5 = sum(all(rows[a][i] is not None and rows[a][i] == rows[b][i] for i in range(5)) for a, b in P_nbl)
claim("each distance-based matrix has the same 58 of the 78 pairs",
      all5 == 58 and all(per[k] == 58 for k in dist5), (all5, [per[k] for k in dist5]))
P_y3 = pairs("yoon3", "TRUE")
claim("10 of the 78 are cospectral for Yoon 3, and these are all Yoon 3 pairs (any n, any degree)",
      per["yoon3"] == 10 and P_y3 <= P_nbl and len(P_y3) == 10, (per["yoon3"], len(P_y3), P_y3 <= P_nbl))
claim("none of the 78 pairs is cospectral for non-3-cycling or non-4-cycling", per["non3cyc"] == 0 and per["non4cyc"] == 0, (per["non3cyc"], per["non4cyc"]))

for k, any_o, same_o in (("nb", 2494578, 2074004), ("nbl", 612876, 62690)):
    a = one(f"SELECT count(*) FROM (SELECT count(*) OVER (PARTITION BY {k}) c FROM cls WHERE {k} IS NOT NULL) WHERE c > 1")
    s = sum(mates_n(k).values())
    claim(f"{k}: {any_o:,} graphs with a mate of some order, {same_o:,} of the same order", (a, s) == (any_o, same_o), (a, s))
    a2 = one(f"SELECT count(*) FROM (SELECT count(*) OVER (PARTITION BY {k}) c FROM cls WHERE {md} AND {k} IS NOT NULL) WHERE c > 1")
    claim(f"{k}, min degree >= 2: every mate has the same order", a2 == sum(mates_n(k, md).values()), a2)

claim("P_4 has 5040 rows for K10 (and no graph has more)",
      one("SELECT max(non4cyc_N) FROM g") == 5040 and one("SELECT non4cyc_N FROM g WHERE n = 10 AND m = 45") == 5040, 5040)
claim("seven edgeless graphs on 4 to 10 vertices", one("SELECT count(*) FROM cls WHERE m = 0 AND n BETWEEN 4 AND 10") == 7, 7)

for ok, text, value in results:
    print(("ok   " if ok else "FAIL ") + text + ("" if ok else f"   -> {value}"))
print(f"{sum(r[0] for r in results)}/{len(results)} claims hold")

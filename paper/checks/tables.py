"""Generate every cospectrality table of the EJC note from the SMOL data (Zenodo version 2).

Counts are numbers of graphs with at least one cospectral mate. For the tables by order,
families are grouped by (n, hash). For the tables by number of edges, which cover the matrices
indexed by edges or paths, a graph counts when another graph of any order shares its hash, and
it is tabulated by its own number of edges.

Writes CSV files to ../tables/ and RSM table snippets to ../tables/*.rsm.
Run: uv run --no-project --with duckdb python tables.py
"""
import csv
import os

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tables")
MATRICES = [  # key, name in tables, exact?
    ("adj", "Adjacency", True), ("kirchhoff", "Laplacian", True),
    ("signless", "Signless Laplacian", True), ("lap", "Normalized Laplacian", True),
    ("dist", "Distance", True), ("distlap", "Distance Laplacian", True),
    ("distsign", "Distance signless Laplacian", True),
    ("distnorm", "Normalized distance Laplacian", True), ("ecc", "Eccentricity", True),
    ("yoon2", "Yoon 2-Laplacian", True), ("yoon3", "Yoon 3-Laplacian", True),
    ("nb", "Non-backtracking", True), ("nbl", "Non-backtracking Laplacian", True),
    ("kblock_family", "$k$-blocking family", True),
    ("non3cyc", "Non-3-cycling", True), ("non4cyc", "Non-4-cycling", True),
]
# Shorter names for the wide tables by order, so that they fit the page width.
SHORT = {"signless": "Signless Lap.", "lap": "Normalized Lap.", "distlap": "Distance Lap.",
         "distsign": "Dist. signless Lap.", "distnorm": "Norm. distance Lap.", "yoon2": "Yoon 2",
         "yoon3": "Yoon 3", "nb": "Non-backtracking", "nbl": "NB Laplacian",
         "kblock_family": "$k$-blocking", "kirchhoff": "Laplacian"}
# Column abbreviations for the tables by order and number of edges (explained in the appendix).
ABBREV = {"adj": "A", "kirchhoff": "L", "signless": "Q", "lap": "NL", "dist": "D", "distlap": "DL",
          "distsign": "DQ", "distnorm": "ND", "ecc": "E", "yoon2": "Y2", "yoon3": "Y3", "nb": "NB",
          "nbl": "NBL", "kblock_family": "KB", "non3cyc": "C3", "non4cyc": "C4"}
RESTRICT_TEXT = {"all": "all graphs", "mindeg2": "graphs of minimum degree at least two",
                 "connected": "connected graphs",
                 "connmindeg2": "connected graphs of minimum degree at least two"}
CAPTION_N = {
    "all": "Number of graphs on $n$ vertices that share their spectrum with another graph on $n$ "
           "vertices, for each matrix. The first row is the number of graphs on $n$ vertices.",
    "mindeg2": "As in :ref:tbl-n-all::, restricted to graphs of minimum degree at least two: the count is "
               "the number of such graphs that share their spectrum with another such graph.",
    "connected": "As in :ref:tbl-n-all::, restricted to connected graphs: the count is the number of "
                 "connected graphs that share their spectrum with another connected graph.",
    "connmindeg2": "As in :ref:tbl-n-all::, restricted to connected graphs of minimum degree at least two: "
                   "the count is the number of such graphs that share their spectrum with another such graph.",
}
CAPTION_M = {
    "all": "Number of graphs with $m$ edges that share their spectrum with at least one other graph on "
           "at most 10 vertices, of any order and any number of edges, for the five matrices indexed by "
           "edges or paths. The second column is the number of graphs with $m$ edges.",
    "mindeg2": "As in :ref:tbl-m-all::, restricted to graphs of minimum degree at least two.",
}
EDGE_INDEXED = ["nb", "nbl", "kblock_family", "non3cyc", "non4cyc"]
RESTRICT = {"all": "TRUE", "mindeg2": "min_degree >= 2", "connected": "dist_spectral_hash IS NOT NULL",
            "connmindeg2": "min_degree >= 2 AND dist_spectral_hash IS NOT NULL"}
NM_RESTRICT = ("all", "mindeg2", "connected")  # restrictions drawn by number of vertices and edges


def fmt(x):
    return f"{x:,}" if x else "0"


def mates(con, key, where, group):
    rows = con.execute(f"""SELECT {group}, sum(c) FROM (SELECT {group}, count(*) c FROM graphs
        WHERE {where} AND {key}_spectral_hash IS NOT NULL GROUP BY {group}, {key}_spectral_hash
        HAVING count(*) > 1) GROUP BY {group}""").fetchall()
    return {r[0]: int(r[1]) for r in rows}


def mates_by_nm(con, key, where):
    """Graphs on n vertices that share their spectrum with another graph on n vertices (of any
    number of edges), tabulated by (n, m)."""
    rows = con.execute(f"""SELECT n, m, count(*) FROM (
        SELECT n, m, count(*) OVER (PARTITION BY n, {key}_spectral_hash) c FROM graphs
        WHERE {where} AND {key}_spectral_hash IS NOT NULL) WHERE c > 1 GROUP BY n, m""").fetchall()
    return {(a, b): int(c) for a, b, c in rows}


def mates_any_order(con, key, where):
    """Graphs, by their number of edges m, that share the matrix's spectrum with another graph
    of any order and any number of edges (the hash encodes the matrix dimension)."""
    rows = con.execute(f"""SELECT m, count(*) FROM graphs WHERE {where} AND {key}_spectral_hash IN (
        SELECT {key}_spectral_hash FROM graphs WHERE {where} AND {key}_spectral_hash IS NOT NULL
        GROUP BY 1 HAVING count(*) > 1) GROUP BY m""").fetchall()
    return {r[0]: int(r[1]) for r in rows}


def rsm_table(label, caption, head, rows):
    lines = [f":table: {{\n  :label: {label}\n}}\n", "  :thead:", "    :tr: " + " : ".join(head) + " ::", "  ::",
             "  :tbody:"]
    lines += ["    :tr: " + " : ".join(r) + " ::" for r in rows]
    lines += ["  ::", "", f"  :caption: {caption}", "", "::", ""]
    return "\n".join(lines)


def main(db):
    os.makedirs(OUT, exist_ok=True)
    con = duckdb.connect(db, read_only=True)
    con.execute("SET threads TO 2")
    ns = list(range(1, 11))

    # Summary per matrix: families, graphs in a family, largest family (families by (n, hash)).
    rows = []
    with open(os.path.join(OUT, "summary.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["matrix", "families", "graphs_in_a_family", "largest"])
        for k, name, _ in MATRICES:
            fam, mem, big = con.execute(f"""SELECT count(*), coalesce(sum(c), 0), coalesce(max(c), 0) FROM (
                SELECT count(*) c FROM graphs WHERE {k}_spectral_hash IS NOT NULL
                GROUP BY n, {k}_spectral_hash HAVING count(*) > 1)""").fetchone()
            w.writerow([k, fam, mem, big])
            rows.append([name, fmt(fam), fmt(mem), fmt(big)])
    with open(os.path.join(OUT, "summary.rsm"), "w") as f:
        f.write(rsm_table("tbl-summary", "Cospectral families per matrix, over all orders $n \\le 10$.",
                          ["matrix", "families", "graphs in a family", "largest family"], rows))

    # Tables by order n.
    for r, where in RESTRICT.items():
        sizes = dict(con.execute(f"SELECT n, count(*) FROM graphs WHERE {where} GROUP BY n").fetchall())
        data = {k: mates(con, k, where, "n") for k, _, _ in MATRICES}
        first = min(n for n in ns if any(data[k].get(n) for k in data))
        cols = [n for n in ns if n >= first]
        with open(os.path.join(OUT, f"by_n_{r}.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["matrix", "exact"] + [f"n={n}" for n in ns] + ["total"])
            w.writerow(["graphs", ""] + [sizes.get(n, 0) for n in ns] + [sum(sizes.values())])
            for k, _, ex in MATRICES:
                w.writerow([k, ex] + [data[k].get(n, 0) for n in ns] + [sum(data[k].values())])
        head = ["matrix"] + [f"$n = {n}$" if n == first else str(n) for n in cols] + ["total"]
        if first > 1:
            head[1] = f"$n \\le {first}$"
        def cell(d, n):
            return fmt(sum(v for m, v in d.items() if m <= n)) if n == first else fmt(d.get(n, 0))
        rows = [["graphs"] + [cell(sizes, n) for n in cols] + [fmt(sum(sizes.values()))]]
        for k, name, ex in MATRICES:
            rows.append([SHORT.get(k, name)] + [cell(data[k], n) for n in cols]
                        + [fmt(sum(data[k].values()))])
        with open(os.path.join(OUT, f"by_n_{r}.rsm"), "w") as f:
            f.write(rsm_table(f"tbl-n-{r}", CAPTION_N[r], head, rows))

    # Tables by order and number of edges (appendix). Each is split into two tables of eight
    # matrices, so that it fits the page width.
    for r in NM_RESTRICT:
        where = RESTRICT[r]
        sizes = dict(((a, b), c) for a, b, c in con.execute(
            f"SELECT n, m, count(*) FROM graphs WHERE {where} GROUP BY n, m").fetchall())
        data = {k: mates_by_nm(con, k, where) for k, _, _ in MATRICES}
        by_n = {k: mates(con, k, where, "n") for k, _, _ in MATRICES}
        for k, _, _ in MATRICES:  # the rows for each n must add up to the table by order
            for n in range(1, 11):
                assert sum(v for (a, _), v in data[k].items() if a == n) == by_n[k].get(n, 0), (r, k, n)
        with open(os.path.join(OUT, f"by_nm_{r}.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["n", "m", "graphs"] + [k for k, _, _ in MATRICES])
            for (n, m) in sorted(sizes):
                w.writerow([n, m, sizes[(n, m)]] + [data[k].get((n, m), 0) for k, _, _ in MATRICES])
        for part, keys in enumerate((MATRICES[:8], MATRICES[8:]), start=1):
            body = [[str(n), str(m), fmt(sizes[(n, m)])] + [fmt(data[k].get((n, m), 0)) for k, _, _ in keys]
                    for (n, m) in sorted(sizes)]
            cap = (f"Number of graphs on $n$ vertices with $m$ edges that share their spectrum with another "
                   f"graph on $n$ vertices ({RESTRICT_TEXT[r]}), part {part} of 2. Abbreviations as in "
                   f":ref:sec-nm::.")
            with open(os.path.join(OUT, f"by_nm_{r}_{part}.rsm"), "w") as f:
                f.write(rsm_table(f"tbl-nm-{r}-{part}", cap, ["$n$", "$m$", "graphs"] + [ABBREV[k] for k, _, _ in keys], body))

    # Tables by number of edges, mates of any order (edge- and path-indexed matrices).
    with open(os.path.join(OUT, "by_m_cross.csv"), "w", newline="") as f:
        w = csv.writer(f)
        res = {}
        for r in ("all", "mindeg2"):
            where = RESTRICT[r]
            res[r] = ({a: c for a, c in con.execute(f"SELECT m, count(*) FROM graphs WHERE {where} GROUP BY m").fetchall()},
                      {k: mates_any_order(con, k, where) for k in EDGE_INDEXED})
        w.writerow(["m"] + [f"{r}:{c}" for r in res for c in ["graphs"] + EDGE_INDEXED])
        for m in range(0, 46):
            w.writerow([m] + [x for r in res for x in [res[r][0].get(m, 0)] + [res[r][1][k].get(m, 0) for k in EDGE_INDEXED]])
    short = {"nb": "NB", "nbl": "NBL", "kblock_family": "$k$-block.", "non3cyc": "non-3-cyc.", "non4cyc": "non-4-cyc."}
    for r in res:
        sizes, data = res[r]
        body = [[str(m), fmt(sizes.get(m, 0))] + [fmt(data[k].get(m, 0)) for k in EDGE_INDEXED]
                for m in range(0, 46) if sizes.get(m, 0)]
        with open(os.path.join(OUT, f"by_m_cross_{r}.rsm"), "w") as f:
            f.write(rsm_table(f"tbl-m-{r}", CAPTION_M[r],
                              ["$m$", "graphs"] + [short[k] for k in EDGE_INDEXED], body))
    print("wrote", sorted(os.listdir(OUT)))


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "data", "smol_v2.duckdb"))

#!/usr/bin/env python3
"""Write the interactive versions of the note's figures as HTML fragments in paper/figs/.

Each fragment holds its data, styles and script, so RSM can inline it into the page with
:figure: {:path: figs/<name>.html :static: <name>.png}. The static PNG files from
make_figures.py and make_count_figures.py remain the fallback for exports and previews.

  figs/fig1_cospectral_connected.html  smallest family per matrix, connected graphs
  figs/fig2_cospectral_mindeg2.html    smallest family per matrix, minimum degree >= 2
  figs/fig3_fraction_by_n.html         fraction of graphs with a mate, by n
  figs/fig4_nm_all.html                fraction by n and m, all graphs
  figs/fig5_nm_connected.html          fraction by n and m, connected graphs
  figs/fig6_nm_mindeg2.html            fraction by n and m, minimum degree >= 2

Run from the repository root:
    uv run python paper/make_interactive_figures.py
"""
import csv
import json
import sys
from pathlib import Path

import networkx as nx
import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from db.graph_data import eigenvalues_for_viz  # noqa: E402
from db.matrices import kblocking_matrix  # noqa: E402
from make_count_figures import MATRICES  # noqa: E402
from make_figures import FAM_CONNECTED, FAM_MINDEG2  # noqa: E402

SRC = HERE / "figs" / "src"
OUT = HERE / "figs"
TAB = HERE / "tables"
FAMILY_KEYS = {
    "Adjacency": "adj", "Laplacian": "kirchhoff", "Signless Laplacian": "signless",
    "Normalized Laplacian": "lap", "Non-backtracking": "nb", "Non-backtracking Laplacian": "nbl",
    "Distance": "dist", "Distance Laplacian": "distlap", "Distance Signless": "distsign",
    "Normalized Distance": "distnorm", "Eccentricity": "ecc", "k-blocking family": "kblock_family",
    "Yoon 2-Laplacian": "yoon2", "Yoon 3-Laplacian": "yoon3", "Non-3-cycling": "non3cyc",
    "Non-4-cycling": "non4cyc",
}
# The figures show names as plain text, so the TeX in "$k$-blocking family" is dropped.
MATRICES = [(k, nm.replace("$k$", "k")) for k, nm in MATRICES]


def r6(x):
    return round(float(x), 6)


# A defective zero eigenvalue comes back from the eigensolver as a cluster of tiny nonzero
# values (up to about 1e-4 for the non-4-cycling matrices here), so values that small are set
# to zero before the spectra of a family are compared and drawn.
ZERO = 1e-3


def snap(re, im):
    return (0.0, 0.0) if abs(complex(re, im)) < ZERO else (r6(re), r6(im))


def layout(G):
    try:
        pos = nx.kamada_kawai_layout(G) if nx.is_connected(G) else nx.spring_layout(G, seed=1)
    except nx.NetworkXException:
        pos = nx.spring_layout(G, seed=1)
    xy = np.array([pos[v] for v in G.nodes()])
    xy -= xy.min(axis=0)
    span = xy.max(axis=0)
    span[span == 0] = 1
    return [[r6(a), r6(b)] for a, b in xy / span]


def spectrum(g6, key):
    e = eigenvalues_for_viz(g6)
    if f"{key}_eigenvalues" in e:
        return "real", [snap(v, 0)[0] for v in (e[f"{key}_eigenvalues"] or [])]
    re, im = e.get(f"{key}_eigenvalues_re") or [], e.get(f"{key}_eigenvalues_im") or []
    return "complex", [list(snap(a, b)) for a, b in zip(re, im)]


def same_spectrum(spectra, what):
    """The graphs of a family are cospectral, so the figure shows their spectrum once. This
    checks that the computed spectra agree (as multisets, to 1e-5) before keeping one."""
    def key(sp):
        return sorted((round(z[0], 5), round(abs(z[1]), 5)) if isinstance(z, list) else (round(z, 5), 0.0) for z in sp)
    ref = key(spectra[0])
    for sp in spectra[1:]:
        k = key(sp)
        assert len(k) == len(ref) and all(abs(a - c) < 1e-5 and abs(b - d) < 1e-5 for (a, b), (c, d) in zip(k, ref)), what
    return spectra[0]


def kblock_spectra(graphs):
    out = {}
    for k in range(2, 12):
        mats = [kblocking_matrix(G, k) for G in graphs]
        if all(M.size == 0 for M in mats):
            break
        out[k] = [[list(snap(z.real, z.imag)) for z in np.linalg.eigvals(M)] if M.size else [] for M in mats]
    return out


def families_data(families):
    out = []
    for name, members in families:
        if not members:
            continue
        key = FAMILY_KEYS[name]
        graphs = [nx.from_graph6_bytes(g.encode()) for g in members]
        entry = {"name": name, "key": key, "graphs": [
            {"g6": g6, "n": G.number_of_nodes(), "m": G.number_of_edges(), "pos": layout(G),
             "edges": [[int(a), int(b)] for a, b in G.edges()]} for g6, G in zip(members, graphs)]}
        if key == "kblock_family":
            sp = kblock_spectra(graphs)
            entry.update(kind="kblock", ks=sorted(sp),
                         spectrum={str(k): same_spectrum(v, (name, k)) for k, v in sp.items()})
        else:
            kinds, spectra = zip(*(spectrum(g6, key) for g6 in members))
            entry.update(kind=kinds[0], spectrum=same_spectrum(list(spectra), name))
        out.append(entry)
    return {"families": out}


def fraction_data():
    def read(name):
        return {r["matrix"]: r for r in csv.DictReader(open(TAB / f"by_n_{name}.csv"))}
    ns = list(range(1, 11))
    a, b = read("all"), read("mindeg2")
    return {"ns": ns,
            "totals": {"all": [int(a["graphs"][f"n={n}"]) for n in ns],
                       "mindeg2": [int(b["graphs"][f"n={n}"]) for n in ns]},
            "matrices": [{"key": k, "name": nm,
                          "all": [int(a[k][f"n={n}"]) for n in ns],
                          "mindeg2": [int(b[k][f"n={n}"]) for n in ns]} for k, nm in MATRICES]}


def heatmap_data(name):
    rows = list(csv.DictReader(open(TAB / f"by_nm_{name}.csv")))
    cells = [[int(r["n"]), int(r["m"]), int(r["graphs"])] for r in rows if int(r["graphs"])]
    rows = [r for r in rows if int(r["graphs"])]
    fr = [int(r[k]) / int(r["graphs"]) for r in rows for k, _ in MATRICES if int(r[k])]
    return {"vmin": min(fr), "cells": cells,
            "matrices": [{"key": k, "name": nm, "counts": [int(r[k]) for r in rows]} for k, nm in MATRICES]}


def write(stem, template, data):
    css = (SRC / "common.css").read_text()
    js = (SRC / "common.js").read_text()
    html = (SRC / template).read_text()
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    for marker in ("/*CSS*/", "/*JS*/", "__DATA__"):
        assert html.count(marker) == 1, (template, marker)
    html = html.replace("/*CSS*/", css).replace("/*JS*/", js).replace("__DATA__", payload)
    html = html.replace("__ID__", "smw-" + stem.split("_")[0])
    (OUT / f"{stem}.html").write_text(html)
    print(f"wrote figs/{stem}.html ({len(html) // 1024} kB)")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    write("fig1_cospectral_connected", "families.html", families_data(FAM_CONNECTED))
    write("fig2_cospectral_mindeg2", "families.html", families_data(FAM_MINDEG2))
    write("fig3_fraction_by_n", "fraction.html", fraction_data())
    write("fig4_nm_all", "heatmap.html", heatmap_data("all"))
    write("fig5_nm_connected", "heatmap.html", heatmap_data("connected"))
    write("fig6_nm_mindeg2", "heatmap.html", heatmap_data("mindeg2"))

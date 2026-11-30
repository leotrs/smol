#!/usr/bin/env python3
"""Render the count figures of the note from the verified tables in tables/*.csv:

  fig3_fraction_by_n     fraction of graphs on n vertices that have a cospectral mate, one
                         panel per matrix, for all graphs and for minimum degree at least two
  fig4_nm_all            fraction with a mate for each number of vertices n and edges m,
  fig5_nm_connected      one panel per matrix (all graphs, connected graphs, minimum degree
  fig6_nm_mindeg2        at least two)

    uv run --no-project --with matplotlib --with numpy python paper/make_count_figures.py
"""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, LogNorm  # noqa: E402

HERE = Path(__file__).parent
TAB = HERE / "tables"

MATRICES = [
    ("adj", "Adjacency"), ("kirchhoff", "Laplacian"), ("signless", "Signless Laplacian"),
    ("lap", "Normalized Laplacian"), ("dist", "Distance"), ("distlap", "Distance Laplacian"),
    ("distsign", "Distance signless Lap."), ("distnorm", "Normalized distance Lap."),
    ("ecc", "Eccentricity"), ("yoon2", "Yoon 2-Laplacian"), ("yoon3", "Yoon 3-Laplacian"),
    ("nb", "Non-backtracking"), ("nbl", "NB Laplacian"), ("kblock_family", "$k$-blocking family"),
    ("non3cyc", "Non-3-cycling"), ("non4cyc", "Non-4-cycling"),
]
BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2, GRID = "#222222", "#555555", "#dddddd"
# One-hue sequential ramp, light to dark.
SEQ = LinearSegmentedColormap.from_list("seq", ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"])
ZERO = "#eeeeee"  # cells with graphs but no graph with a mate

plt.rcParams.update({"font.size": 7, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.labelcolor": INK, "axes.titlecolor": INK})


def read_by_n(name):
    rows = {r["matrix"]: r for r in csv.DictReader(open(TAB / f"by_n_{name}.csv"))}
    ns = list(range(1, 11))
    graphs = np.array([int(rows["graphs"][f"n={n}"]) for n in ns], dtype=float)
    frac = {}
    for key, _ in MATRICES:
        c = np.array([int(rows[key][f"n={n}"]) for n in ns], dtype=float)
        frac[key] = np.where(graphs > 0, c / np.where(graphs > 0, graphs, 1), np.nan)
    return np.array(ns), frac


def fig_fraction_by_n():
    ns, all_ = read_by_n("all")
    _, md2 = read_by_n("mindeg2")
    fig, axes = plt.subplots(4, 4, figsize=(6.3, 5.6), sharex=True, sharey=True)
    for ax, (key, title) in zip(axes.flat, MATRICES):
        for frac, color, marker, label in ((all_[key], BLUE, "o", "all graphs"),
                                            (md2[key], ORANGE, "s", "minimum degree at least two")):
            y = np.where(frac > 0, frac, np.nan)  # zeros cannot be drawn on a log scale
            ax.plot(ns, y, color=color, lw=1.2, marker=marker, ms=2.8, label=label)
        ax.set_yscale("log")
        ax.set_ylim(1e-7, 1.5)
        ax.set_xticks([4, 6, 8, 10])
        ax.set_title(title, fontsize=7, pad=2)
        ax.grid(True, color=GRID, lw=0.5)
        ax.spines[["top", "right"]].set_visible(False)
    for ax in axes[-1]:
        ax.set_xlabel("$n$")
    for ax in axes[:, 0]:
        ax.set_ylabel("fraction with a mate")
    h, lab = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=2, frameon=False, fontsize=7, bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    save(fig, "fig3_fraction_by_n")


def fig_nm(name, stem):
    rows = list(csv.DictReader(open(TAB / f"by_nm_{name}.csv")))
    fracs = [int(r[k]) / int(r["graphs"]) for r in rows for k, _ in MATRICES if int(r["graphs"]) and int(r[k])]
    norm = LogNorm(vmin=min(fracs), vmax=1)
    fig, axes = plt.subplots(4, 4, figsize=(6.3, 6.0), sharex=True, sharey=True)
    for ax, (key, title) in zip(axes.flat, MATRICES):
        grid = np.full((10, 46), np.nan)
        zero = np.zeros((10, 46), dtype=bool)
        for r in rows:
            n, m, g, c = int(r["n"]), int(r["m"]), int(r["graphs"]), int(r[key])
            if g == 0:
                continue
            if c == 0:
                zero[n - 1, m] = True
            else:
                grid[n - 1, m] = c / g
        ax.imshow(np.where(zero, 1.0, np.nan), cmap=LinearSegmentedColormap.from_list("z", [ZERO, ZERO]),
                  origin="lower", aspect="auto", extent=(-0.5, 45.5, 0.5, 10.5), vmin=0, vmax=1, interpolation="nearest")
        im = ax.imshow(grid, cmap=SEQ, norm=norm, origin="lower", aspect="auto",
                       extent=(-0.5, 45.5, 0.5, 10.5), interpolation="nearest")
        ax.set_title(title, fontsize=7, pad=2)
        ax.set_xticks([0, 15, 30, 45])
        ax.set_yticks([2, 4, 6, 8, 10])
        ax.spines[["top", "right"]].set_visible(False)
    for ax in axes[-1]:
        ax.set_xlabel("$m$")
    for ax in axes[:, 0]:
        ax.set_ylabel("$n$")
    fig.tight_layout(rect=(0, 0, 0.9, 1))
    cax = fig.add_axes((0.92, 0.25, 0.015, 0.5))
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("fraction of graphs with a mate")
    cb.outline.set_edgecolor(INK2)
    save(fig, stem)


def save(fig, stem):
    fig.savefig(HERE / f"{stem}.png", dpi=300, bbox_inches="tight")
    fig.savefig(HERE / f"{stem}.pdf", bbox_inches="tight")
    plt.close(fig)
    print("wrote", stem)


if __name__ == "__main__":
    fig_fraction_by_n()
    fig_nm("all", "fig4_nm_all")
    fig_nm("connected", "fig5_nm_connected")
    fig_nm("mindeg2", "fig6_nm_mindeg2")

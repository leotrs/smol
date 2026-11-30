"""Convert the RSM LaTeX export (pdf/note.tex) into a single EJC LaTeX file (ejc/note_ejc.tex)
that uses e-jc.sty as in ejc-sample.tex: EJC preamble and front matter, \\cite and \\ref instead
of hard-coded numbers, PDF figures, a thebibliography built from the references in
note_src.rsm, and ASCII only.

Run from paper/: uv run --no-project python ejc/make_ejc.py
"""
import re
from pathlib import Path

paper = Path(__file__).resolve().parent.parent
tex = (paper / "pdf" / "note.tex").read_text()
src = (paper / "note_src.rsm").read_text()

abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, re.S).group(1).strip()
body = re.split(r"\\section\*?\{References\}", tex.split("\\end{abstract}", 1)[1], maxsplit=1)[0].strip()
# Newer RSM exports number sections and theorem-like blocks through these two macros, which
# are defined in the RSM preamble only. EJC numbers them itself.
body = re.sub(r"\\renewcommand\{\\rsm(?:blockname|secnum)\}\{[^}]*\}\n+", "", body)
assert "\\rsm" not in body, "RSM macro left in the body"

# Citations: {[}\hyperref[ref-a]{3}, \hyperref[ref-b]{2}{]} -> \cite{a,b}
def cite(m):
    keys = re.findall(r"\\hyperref\[ref-([^\]]+)\]\{\d+\}", m.group(1))
    return "\\cite{" + ",".join(keys) + "}"
body = re.sub(r"\{\[\}((?:\\hyperref\[ref-[^\]]+\]\{\d+\}(?:,\s*)?)+)\{\]\}", cite, body)
# Internal references: \hyperref[lab]{Lemma 3.1} -> Lemma~\ref{lab}
body = re.sub(r"\\hyperref\[([^\]]+)\]\{(Lemma|Table|Figure|Section|Theorem|Appendix)\s+[\w.]+\}", r"\2~\\ref{\1}", body)
assert "\\hyperref" not in body and "{[}" not in body, "unconverted reference left"
# Figures: PDF files at full text width.
# The RSM export drops :scale:, so figures narrower than the text are listed here.
WIDTH = {}
body = re.sub(r"\\pandocbounded\{\\includegraphics\[[^\]]*\]\{([^}]+)\.png\}\}",
              lambda m: f"\\includegraphics[width={WIDTH.get(m.group(1), chr(92) + 'textwidth')}]{{{m.group(1)}.pdf}}", body)
# The RSM export does not mark the appendix, so it is started before its first section.
assert body.count("\\section{Connected graphs}") == 1
body = body.replace("\\section{Connected graphs}", "\\appendix\n\\section{Connected graphs}")

# Tables: the RSM export writes every table as a longtable, which LaTeX breaks across pages.
# Each one becomes a table float, which never breaks. Tables of more than 38 rows are set in
# a smaller font, and tables with more than MAX_ROWS rows are
# cut into several tables of at most MAX_ROWS rows each, at changes of n where possible, and
# every part after the first says which rows it holds.
MAX_ROWS = 46
LONGTABLE = re.compile(r"\\begin\{longtable\}\[\]\{([^\n]*)\}\n\\caption\{(.*?)\}\\label\{([^}]*)\}"
                       r"\\tabularnewline\n\\toprule\\noalign\{\}\n(.*?)\\\\\n\\midrule\\noalign\{\}\n"
                       r".*?\\endlastfoot\n(.*?)\\end\{longtable\}", re.S)


def cells(row):
    return [c.strip() for c in row.split("&")]


def parts_of(rows, by_n):
    if not by_n:
        groups = [rows]
    else:
        groups = []
        for r in rows:
            if groups and cells(groups[-1][-1])[0] == cells(r)[0]:
                groups[-1].append(r)
            else:
                groups.append([r])
    pieces = []
    for g in groups:
        k = -(-len(g) // MAX_ROWS)
        size = -(-len(g) // k)
        pieces += [g[i:i + size] for i in range(0, len(g), size)]
    parts = [[]]
    for p in pieces:
        if parts[-1] and len(parts[-1]) + len(p) > MAX_ROWS:
            parts.append([])
        parts[-1] += p
    return parts


def float_table(m):
    spec, caption, label, header, body = m.groups()
    rows = [r.strip() + " \\\\" for r in re.split(r"\\\\\s*\n", body) if r.strip()]
    by_n = header.split("&")[0].strip() == "\\(n\\)"
    parts = parts_of(rows, by_n) if len(rows) > MAX_ROWS else [rows]
    out = []
    for i, part in enumerate(parts):
        if i == 0:
            cap = f"\\caption{{{caption}}}\\label{{{label}}}"
        else:
            first, last = cells(part[0]), cells(part[-1])
            if by_n:
                span = f"\\((n, m)\\) from \\(({first[0]}, {first[1]})\\) to \\(({last[0]}, {last[1]})\\)"
            else:
                span = f"{header.split('&')[0].strip()} from {first[0]} to {last[0]}"
            cap = f"\\caption{{As in Table~\\ref{{{label}}}, rows with {span}.}}"
        size = "\\footnotesize\\renewcommand{\\arraystretch}{0.9}\n" if len(part) > 38 else ""
        out.append("\\begin{table}[htbp]\n\\centering\n" + size + cap + "\n\\begin{tabular}{" + spec + "}\n\\toprule\n"
                   + header.strip() + " \\\\\n\\midrule\n" + "\n".join(part) + "\n\\bottomrule\n\\end{tabular}\n\\end{table}")
    return "\n\n".join(out)


n_longtables = body.count("\\begin{longtable}")
body, n_done = LONGTABLE.subn(float_table, body)
assert n_done == n_longtables and "longtable" not in body, "a longtable was not converted"

# Appendix layout: floats would otherwise drift past the next headings, leaving a page of
# empty headings followed by the references. So the main-text floats are flushed before the
# appendix, each appendix section starts on a new page, and its tables and figures are placed
# right where they are defined ([H], float package), in a smaller font so that a table of
# MAX_ROWS rows fits on the page together with the heading.
main, appendix = body.split("\\appendix\n", 1)
appendix = appendix.replace("\\section{", "\\clearpage\n\\section{")
appendix = appendix.replace("\\begin{table}[htbp]\n\\centering\n", "\\begin{table}[H]\n\\centering\n\\small\n")
appendix = re.sub(r"\\begin\{figure\}(\[[^\]]*\])?\n", lambda m: "\\begin{figure}[H]\n", appendix)
# Slightly narrower appendix figures, so that the first one fits below the section's text.
appendix = appendix.replace("\\includegraphics[width=\\textwidth]", "\\includegraphics[width=0.86\\textwidth]")
body = main + "\\clearpage\n\\appendix\n" + appendix


def bib_items(rsm):
    block = rsm.split(":references:", 1)[1]
    items = []
    for kind, key, fields in re.findall(r"@(\w+)\{([^,]+),(.*?)\n\}", block, re.S):
        f = dict(re.findall(r"(\w+)=\{(.*?)\},?\n", fields + "\n"))
        authors = f.get("author", "").replace(" and ", ", ")
        parts = [authors, "\\emph{" + f.get("title", "") + "}"]
        venue = f.get("journal", "")
        if f.get("volume"):
            venue += f" {f['volume']}"
            if f.get("number"):
                venue += f"({f['number']})"
        if venue:
            parts.append(venue)
        parts.append(f"({f.get('year', '')})")
        line = ", ".join(p for p in parts[:-1] if p) + " " + parts[-1] + "."
        if f.get("doi"):
            line += " \\doi{" + f["doi"].replace("https://doi.org/", "") + "}"
        elif f.get("url"):
            line += " \\url{" + f["url"] + "}"
        items.append(f"\\bibitem{{{key}}} {line}")
    return items

title = re.search(r"^# (.+?) \{", src, re.M).group(1)
out = f"""\\documentclass[12pt]{{article}}
\\usepackage[amsmath]{{e-jc}}
\\usepackage{{graphicx}}
\\usepackage{{booktabs,array,float}}
\\setlength{{\\tabcolsep}}{{3.5pt}}

\\title{{{title}}}
\\author{{Leo Torres}}
\\authortext{{}}{{Nora - Center for Science Communication (\\email{{leo@leotrs.com}}).}}

\\dateline{{TBD}}{{TBD}}{{TBD}}
\\MSC{{05C50, 05C30}}
\\Copyright{{The author. Released under the CC BY license (International 4.0).}}

\\begin{{document}}
\\maketitle

\\begin{{abstract}}
{abstract}
\\end{{abstract}}

{body}

\\clearpage
\\begin{{thebibliography}}{{99}}
""" + "\n\n".join(bib_items(src)) + """

\\end{thebibliography}

\\end{document}
"""
# ASCII only (EJC rule): accented letters as LaTeX macros.
for a, b in {"ü": '\\"{u}', "é": "\\'{e}", "ö": '\\"{o}', "ć": "\\'{c}", "–": "--", "—": "---", "’": "'"}.items():
    out = out.replace(a, b)
bad = sorted({c for c in out if ord(c) > 127})
assert not bad, f"non-ASCII characters left: {bad}"
(paper / "ejc" / "note_ejc.tex").write_text(out)
print("wrote ejc/note_ejc.tex")

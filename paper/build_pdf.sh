#!/bin/zsh
# note_src.rsm -> note.rsm -> pdf/note.pdf. The LaTeX export gets narrower table column gaps so
# that the 10-column tables by order fit the page width.
set -e
cd "$(dirname "$0")"
uv run --no-project python build_note.py
uv run --project ~/aris/rsm rsm check note.rsm 2>&1 | grep -v LINT || true
mkdir -p pdf
rsm export note.rsm --to latex -o pdf/note.tex 2>/dev/null
cp braiid.sty fig1_cospectral_connected.png fig2_cospectral_mindeg2.png fig3_fraction_by_n.png fig4_nm_all.png fig5_nm_connected.png fig6_nm_mindeg2.png pdf/
sed -i '' 's/\\begin{document}/\\setlength{\\tabcolsep}{3.5pt}\n\\begin{document}/' pdf/note.tex
cd pdf
xelatex -interaction=nonstopmode note.tex > build.log 2>&1
xelatex -interaction=nonstopmode note.tex > build.log 2>&1
grep -E "^!|Output written|Overfull.*alignment" build.log || true

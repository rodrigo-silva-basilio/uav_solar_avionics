# Build the report. Requires texlive-latex-recommended and latexmk.
main.pdf: $(wildcard *.tex) references.bib
	latexmk -pdf -interaction=nonstopmode main.tex

clean:
	latexmk -C
	rm -f *.aux *.log *.out *.toc *.fls *.fdb_latexmk

.PHONY: clean

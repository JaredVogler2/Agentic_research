#!/bin/sh
set -eu
cd "$(dirname "$0")"
work=$(mktemp -d)
export SOURCE_DATE_EPOCH=1797120000
export FORCE_SOURCE_DATE=1
for pass in 1 2; do
  pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error -output-directory="$work" evidence.tex >"$work/build.txt" || { tail -35 "$work/build.txt"; exit 1; }
done
grep -E 'Overfull|Warning:|Output written' "$work/build.txt" || :
cp "$work/evidence.pdf" evidence.pdf

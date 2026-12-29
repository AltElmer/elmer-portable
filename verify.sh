#!/usr/bin/env bash
# Unpacks an archive and solves with it, on a machine that did not build it:  verify.sh <folder with the .tar.gz> <Elmer's ComponentResistance test>
# One of Elmer's own tests (StatCurrentSolve, a Fortran module loaded at run time), then the added modules' tests and the test of the patches.
set -euo pipefail
self=$(cd "$(dirname "$0")" && pwd)
archive=$(ls "$1"/*.tar.gz)
tar xzf "$archive"
d="$PWD/$(basename "$archive" .tar.gz)"
cat "$d/BUILD-INFO.txt"
exe=; [ -f "$d/bin/ElmerSolver.exe" ] && exe=.exe
cp -r "$2" case
(
  cd case
  export ELMER_HOME="$d" OMP_NUM_THREADS=1
  if command -v cygpath >/dev/null; then ELMER_HOME=$(cygpath -w "$d"); fi
  "$d/bin/ElmerGrid$exe" 1 2 blocks.grd > grid.log 2>&1 || { cat grid.log; echo "::error::ElmerGrid failed"; exit 1; }
  "$d/bin/ElmerSolver$exe" case.sif > solver.log 2>&1 || { tail -n 60 solver.log; echo "::error::ElmerSolver failed"; exit 1; }
  grep -m1 -i 'version' solver.log || true
  tail -n 8 solver.log
  [ "$(tr -d '[:space:]' < TEST.PASSED 2>/dev/null)" = "1" ] || { echo "::error::ComponentResistance did not pass"; exit 1; }
)
echo "ok: solved ComponentResistance on $(uname -sm)"
for py in /usr/bin/python3 python3 python; do "$py" -c "" 2>/dev/null && break; done
"$py" "$self/modules/test_ElementAssembly.py" "$d" work-modules
"$py" "$self/patches/test_input_lengths.py" "$d" work-lengths

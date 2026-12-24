#!/usr/bin/env bash
# Compiles the modules in this folder against a freshly installed Elmer and puts them, with their source, beside
# Elmer's own:  build.sh <install folder> [<gfortran, with options>]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
install=$1; fc=${2:-gfortran}
lib="$install/share/elmersolver/lib"
own=$(ls "$lib"/StatCurrentSolve.* | head -1)
suffix=".${own##*.}"
pic=-fPIC; [ "$suffix" = .dll ] && pic=
mods=$(mktemp -d)
mkdir -p "$install/share/elmersolver/src"
for src in "$here"/*.F90; do
  name=$(basename "$src" .F90)
  $fc "$src" -o "$lib/$name$suffix" -shared $pic -O2 -fopenmp -fallow-argument-mismatch \
    -DCONTIG= -DUSE_ISO_C_BINDINGS -DUSE_ARPACK -J "$mods" -I "$install/share/elmersolver/include" \
    -L "$install/bin" -L "$install/lib" -L "$install/lib/elmersolver" -lelmersolver
  cp "$src" "$install/share/elmersolver/src/"
  echo "added $name$suffix"
done

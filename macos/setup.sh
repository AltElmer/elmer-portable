#!/usr/bin/env bash
# Tools that compile Elmer for macOS on Linux x86-64, without a Mac and without Apple's SDK:  setup.sh <folder> <arm64|x86_64>
#
# Fortran: conda-forge's GCC for <arch>-apple-darwin.  C and C++: "zig cc", which brings the headers and the stubs of
# libSystem that Apple publishes.  The method is that of https://github.com/Foadsf/floss-macos-gui-mwe.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/TOOLS"
# conda-forge and zig each name the two processors their own way
case "${2:?setup.sh <folder> <arm64|x86_64>}" in
  arm64) platform=osx-arm64; zig_arch=aarch64 ;;
  x86_64) platform=osx-64; zig_arch=x86_64 ;;
  *) echo "unknown processor $2" >&2; exit 1 ;;
esac
mkdir -p "$1"; top=$(cd "$1" && pwd)
fetch() {
  curl -fsSL --retry 3 -o "$top/download" "$1"
  echo "$2  $top/download" | sha256sum -c -
  mkdir -p "$top/$3" && tar xf "$top/download" -C "$top/$3" --strip-components=1 && rm "$top/download"
}
fetch "$ZIG_URL" "$ZIG_SHA256" zig
fetch "$RCODESIGN_URL" "$RCODESIGN_SHA256" rcodesign
conda=${CONDA_EXE:-${CONDA:-/usr/share/miniconda}/bin/conda}
"$conda" create -y -q -p "$top/cross" --override-channels -c conda-forge ${CROSS//PLATFORM/$platform}
CONDA_SUBDIR=$platform CONDA_OVERRIDE_OSX=15.0 "$conda" create -y -q -p "$top/target" --override-channels -c conda-forge $TARGET

# what the linker of the Fortran compiler finds instead of Apple's SDK
mkdir -p "$top/sysroot/usr/lib"
cp "$top/zig/lib/libc/darwin/libSystem.tbd" "$top/sysroot/usr/lib/"
for n in c m dl pthread System.B; do ln -sf libSystem.tbd "$top/sysroot/usr/lib/lib$n.tbd"; done

mkdir -p "$top/bin"
for lang in cc c++; do
  cat > "$top/bin/zig-$lang" <<EOF
#!/usr/bin/env bash
# zig takes the target from here, so what CMake says about Apple's SDK is dropped
args=() omp=0 link=1
while [ \$# -gt 0 ]; do
  case "\$1" in
    -isysroot|-arch) shift ;;
    -mmacosx-version-min=*|-mmacos-version-min=*) ;;
    -integrated-as|-Q) ;;
    -fopenmp|-fopenmp=*) args+=(-fopenmp=libomp -I$top/target/include); omp=1 ;;
    -c|-E|-S) link=0; args+=("\$1") ;;
    *) args+=("\$1") ;;
  esac
  shift
done
[ "\$omp\$link" = 11 ] && args+=(-L$top/target/lib -lomp)
exec "$top/zig/zig" $lang -target $zig_arch-macos.$MACOS_MIN "\${args[@]}"
EOF
  chmod +x "$top/bin/zig-$lang"
done
# the assembler of the Fortran compiler is a front for a clang that conda-forge leaves out: zig has one
for as in "$top"/cross/bin/"$2"-apple-darwin*-as "$top"/cross/libexec/gcc/"$2"-apple-darwin*/*/as; do
  rm -f "$as"
  cat > "$as" <<EOF
#!/usr/bin/env bash
args=()
for a in "\$@"; do [ "\$a" = -v ] || args+=("\$a"); done
exec "$top/bin/zig-cc" -c -x assembler "\${args[@]}"
EOF
  chmod +x "$as"
done

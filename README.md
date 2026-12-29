# Portable Elmer FEM

Self-contained builds of the [Elmer FEM](https://github.com/ElmerCSC/elmerfem) solver for Linux, macOS and Windows. Each is built from an **upstream release with two small [fixes](patches)** and runs on a machine with nothing installed.

Elmer's developers publish source releases. Their prebuilt binaries cover Windows only, and Linux users get distribution packages that install into the system. This repository holds no Elmer source, only the fixes and the one module it adds. Its CI fetches the upstream release named in [`ELMER_VERSION`](ELMER_VERSION) (tag and commit, checked against each other), applies the fixes, builds it, and copies in every shared library the binaries need. Before anything is published, it checks each archive on a clean machine.

## Download

Every [release](../../releases) has one archive per platform and a `SHA256SUMS` file:

| Archive | Runs on |
|---|---|
| `elmerfem-<version>-linux-x86_64.tar.gz` | Linux x86-64 with glibc 2.35 or newer (Ubuntu 22.04, Debian 12, RHEL 9 or later) |
| `elmerfem-<version>-linux-arm64.tar.gz` | Linux arm64, same glibc floor |
| `elmerfem-<version>-macos-arm64.tar.gz` | macOS 11 or newer on Apple silicon |
| `elmerfem-<version>-macos-x86_64.tar.gz` | macOS 11 or newer on Intel Macs (since v26.2.1-4); never run on a Mac |
| `elmerfem-<version>-windows-x86_64.tar.gz` | Windows 10/11 x64; Windows on ARM through x64 emulation |

Unpack anywhere, set `ELMER_HOME` to the unpacked folder, and run `bin/ElmerSolver case.sif` and `bin/ElmerGrid`. Each folder carries a `BUILD-INFO.txt` naming the upstream commit and the build run.

## What is in an archive

- ElmerSolver and ElmerGrid, the solver modules and MATC.
- One added solver module, `ElementAssembly`, compiled from [`modules/`](modules) against the release (since v26.2.1-2). It assembles and solves element matrices given in a file, with constraints between displacements: static and modal analysis, and since v26.2.1-3 also buckling, harmonic and transient analysis. It comes from [Elmer Studio](https://github.com/AltElmer/ElmerStudio). Its source is in each archive under `share/elmersolver/src`.
- All builds are serial. Open MPI loads its plugins and help files from fixed system paths, so it cannot be bundled relocatably, and Microsoft MPI is a separate system runtime on Windows. The macOS archives up to v26.2.1-2 also had Open MPI and `bin/ElmerSolver_mpi`; use `bin/ElmerSolver`, as on the other platforms.
- Not included: ElmerGUI, ElmerPost and ElmerIce.

## Fixes to Elmer

Up to v26.2.1-4 the archives were built from the unmodified source. Since v26.2.1-5 the build applies the files in [`patches/`](patches), which are also in each archive under `share/elmersolver/patches`:

- **`matc-long-expressions`**: MATC copied an expression into a buffer of 4096 characters without checking its length. The end of a longer one was cut off without a message, so ElmerSolver could finish with a wrong solution, or it crashed. It is now refused with its length. Error messages of any length fit too, ElmerSolver no longer exits with 0 after an error in an expression, and the `matc` program ends when its input does.
- **`elmergrid-long-names`**: names of bodies and boundaries of more than 50 characters overwrote other memory in ElmerGrid. They now fit up to the longest line that it reads.

## Hardware and vendor neutral

- **No CPU tuning:** no `-march`/`-mcpu` flags, so every binary targets the architecture's baseline CPU.
- **Run-time CPU choice:** linear algebra is OpenBLAS, which picks CPU-specific kernels at run time.
- **No vendor libraries:** no MKL, no GPU or vendor runtime.
- **Checked:** the Linux x86-64 archive is also run under QEMU emulating the baseline x86-64 CPU.

## How each release is checked

The build fails, and nothing is published, if any of these fails:

1. **Library resolution:** every executable, solver module and bundled library has to resolve to a file inside the archive or to the operating system itself. On Linux, no library may come from the build runner. For macOS, every file also has to be for the archive's processor (arm64 or x86_64), signed, and made for macOS 11.
2. **Clean-machine solve:** the published archive is unpacked on fresh runners and solves Elmer's own `ComponentResistance` test (ElmerGrid mesh, StatCurrentSolve). It has to write `TEST.PASSED`. The runners are:
   - Ubuntu 22.04 and 24.04, x86-64 and arm64;
   - Windows x64, and Windows on ARM;
   - macOS arm64, if GitHub provides a runner within ten minutes. A failure there holds back the macOS archive. Without a runner it is published, and the release notes say that it has not run on a Mac.

   The Intel macOS archive is not run at all: its files are checked on Linux, and the release notes say so.
3. **Added module:** `ElementAssembly` has to reproduce exact static, modal, buckling, harmonic and transient answers on the same runners.
4. **Fixes:** long names and expressions, just below and above the limit, on the same runners.
5. **Baseline CPU:** the same solves again on the baseline x86-64 CPU under QEMU.

## macOS without a Mac

GitHub's macOS runners are scarce and often cancelled, so the macOS archives are compiled on Linux ([`macos/`](macos)), without a Mac and without Apple's SDK:

- **Fortran:** conda-forge's GCC for `arm64-apple-darwin` and `x86_64-apple-darwin`.
- **C and C++:** `zig cc`, which brings the headers and stubs of macOS's system library.
- **Signing:** `rcodesign`, ad hoc. Apple silicon runs no unsigned code.

The versions are pinned in [`macos/TOOLS`](macos/TOOLS). The method comes from [floss-macos-gui-mwe](https://github.com/Foadsf/floss-macos-gui-mwe). The signature is not a notarized one: macOS may block an archive downloaded with a browser until you run `xattr -dr com.apple.quarantine <folder>`.

## Making a release

1. Change [`ELMER_VERSION`](ELMER_VERSION) to the new upstream tag and its commit (`git ls-remote https://github.com/ElmerCSC/elmerfem 'refs/tags/<tag>^{}'`).
2. Let CI pass.
3. Push a tag `v<elmer-version>-<n>`, for example `v26.2.1-1`; `<n>` counts rebuilds of the same upstream release.

## License

The archives contain Elmer FEM, licensed under GPL-2.0-or-later (ElmerSolver) and LGPL-2.1 (libraries); the licenses are in each archive as `LICENSES_GPL.txt`. The corresponding source is the upstream tag named in `BUILD-INFO.txt`; the fixes and the added module (GPL-2.0-or-later) come with their own source. The build scripts in this repository are GPL-3.0-or-later.

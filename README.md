# Portable Elmer FEM

Self-contained builds of the [Elmer FEM](https://github.com/ElmerCSC/elmerfem) solver for Linux, macOS and Windows. Each is built from an **unmodified upstream release** and runs on a machine with nothing installed.

Elmer's developers publish source releases. Their prebuilt binaries cover Windows only, and Linux users get distribution packages that install into the system. This repository holds no Elmer source, only the one module it adds. Its CI fetches the upstream release named in [`ELMER_VERSION`](ELMER_VERSION) (tag and commit, checked against each other), builds it, and copies in every shared library the binaries need. Before anything is published, it checks each archive on a clean machine.

## Download

Every [release](../../releases) has one archive per platform and a `SHA256SUMS` file:

| Archive | Runs on |
|---|---|
| `elmerfem-<version>-linux-x86_64.tar.gz` | Linux x86-64 with glibc 2.35 or newer (Ubuntu 22.04, Debian 12, RHEL 9 or later) |
| `elmerfem-<version>-linux-arm64.tar.gz` | Linux arm64, same glibc floor |
| `elmerfem-<version>-macos-arm64.tar.gz` | macOS on Apple silicon (best effort: published only when its build and check passed) |
| `elmerfem-<version>-windows-x86_64.tar.gz` | Windows 10/11 x64; Windows on ARM through x64 emulation |

Unpack anywhere, set `ELMER_HOME` to the unpacked folder, and run `bin/ElmerSolver case.sif` and `bin/ElmerGrid`. Each folder carries a `BUILD-INFO.txt` naming the upstream commit and the build run.

## What is in an archive

- ElmerSolver and ElmerGrid, the solver modules and MATC.
- One added solver module, `ElementAssembly`, compiled from [`modules/`](modules) against the unmodified release (since v26.2.1-2). It assembles and solves element matrices given in a file, with constraints between displacements: static and modal analysis, and since v26.2.1-3 also buckling, harmonic and transient analysis. It comes from [Elmer Studio](https://github.com/AltElmer/ElmerStudio). Its source is in each archive under `share/elmersolver/src`.
- The Linux and Windows builds are serial. Open MPI loads its plugins and help files from fixed system paths, so it cannot be bundled relocatably on Linux, and Microsoft MPI is a separate system runtime on Windows. The macOS archive includes Open MPI.
- Not included: ElmerGUI, ElmerPost and ElmerIce.

## Hardware and vendor neutral

- **No CPU tuning:** no `-march`/`-mcpu` flags, so every binary targets the architecture's baseline CPU.
- **Run-time CPU choice:** linear algebra is OpenBLAS, which picks CPU-specific kernels at run time.
- **No vendor libraries:** no MKL, no GPU or vendor runtime.
- **Checked:** the Linux x86-64 archive is also run under QEMU emulating the baseline x86-64 CPU.

## How each release is checked

The build fails, and nothing is published, if any of these fails:

1. **Library resolution:** every executable, solver module and bundled library has to resolve to a file inside the archive or to the operating system itself. On Linux, no library may come from the build runner.
2. **Clean-machine solve:** the published archive is unpacked on fresh runners and solves Elmer's own `ComponentResistance` test (ElmerGrid mesh, StatCurrentSolve). It has to write `TEST.PASSED`. The runners are:
   - Ubuntu 22.04 and 24.04, x86-64 and arm64;
   - macOS arm64, with Homebrew's packages moved out of reach (best effort: a failure there holds back only the macOS archive);
   - Windows x64, and Windows on ARM.
3. **Added module:** `ElementAssembly` has to reproduce exact static, modal, buckling, harmonic and transient answers on the same runners.
4. **Baseline CPU:** the same solves again on the baseline x86-64 CPU under QEMU.

## Making a release

1. Change [`ELMER_VERSION`](ELMER_VERSION) to the new upstream tag and its commit (`git ls-remote https://github.com/ElmerCSC/elmerfem 'refs/tags/<tag>^{}'`).
2. Let CI pass.
3. Push a tag `v<elmer-version>-<n>`, for example `v26.2.1-1`; `<n>` counts rebuilds of the same upstream release.

## License

The archives contain Elmer FEM, licensed under GPL-2.0-or-later (ElmerSolver) and LGPL-2.1 (libraries); the licenses are in each archive as `LICENSES_GPL.txt`. The corresponding source is the upstream tag named in `BUILD-INFO.txt`; the added module (GPL-2.0-or-later) comes with its own source. The build scripts in this repository are GPL-3.0-or-later.

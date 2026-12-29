"""Makes an Elmer cross-compiled for macOS self-contained, and proves it:  bundle.py <install folder> <tools folder of setup.sh> <oldest macOS> <arm64|x86_64>

Copies the libraries it needs into lib/bundled, makes every path relative, signs every file (macOS on Apple silicon runs no
unsigned code), and then reads each file again: right processor and macOS version, signed, and every library it names is found
through its own search paths inside the archive or belongs to macOS.

The Mach-O reader follows tools/macpack/macho.py of https://github.com/Foadsf/floss-macos-gui-mwe (MIT).
"""
import glob
import os
import struct
import subprocess
import sys

NAMES, RPATH, BUILD, MINOS, SIGNATURE, OWN = {0x0C, 0x80000018, 0x8000001F, 0x20, 0x80000023}, 0x8000001C, 0x32, 0x24, 0x1D, 0x0D
SYSTEM = ("/usr/lib/", "/System/Library/")
# processor: the CPU type and subtype of its Mach-O files (the baseline subtype: not arm64e, not x86_64h)
CPUS = {"arm64": (0x0100000C, 0), "x86_64": (0x01000007, 3)}


class MachO:
    def __init__(self, path):
        self.path, self.needs, self.rpaths, self.minos, self.signed, self.own = path, [], [], None, False, None
        with open(path, "rb") as f:
            data = f.read()
        _magic, self.cpu, self.sub, self.type, count = struct.unpack_from("<5I", data)
        off = 32
        for _ in range(count):
            cmd, size = struct.unpack_from("<2I", data, off)
            text = lambda: data[off + struct.unpack_from("<I", data, off + 8)[0]:off + size].split(b"\0", 1)[0].decode()  # noqa: E731,B023
            if cmd in NAMES:
                self.needs.append(text())
            elif cmd == OWN:
                self.own = text()
            elif cmd == RPATH:
                self.rpaths.append(text())
            elif cmd in (BUILD, MINOS):
                v = struct.unpack_from("<I", data, off + (12 if cmd == BUILD else 8))[0]
                self.minos = (v >> 16, v >> 8 & 255)
            elif cmd == SIGNATURE:
                self.signed = True
            off += size


def binaries(top):
    for folder, _dirs, files in os.walk(top):
        for name in sorted(files):
            p = os.path.join(folder, name)
            if not os.path.islink(p):
                with open(p, "rb") as f:
                    if f.read(4) == b"\xcf\xfa\xed\xfe":
                        yield MachO(p)


def thin(data, arch):
    """The part for one processor of a library that carries several processors' code (conda-forge's libgcc_s does)."""
    if data[:4] == b"\xca\xfe\xba\xbe":
        for i in range(struct.unpack_from(">I", data, 4)[0]):
            cpu, sub, start, size, _align = struct.unpack_from(">5I", data, 8 + 20 * i)
            if (cpu, sub & 0xFFFFFF) == CPUS[arch]:
                return data[start:start + size]
    return data


def run(*cmd):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if r.returncode:
        sys.exit("%s\n%s" % (" ".join(cmd), r.stdout))


def search_path(folder, here):
    """How a binary in the folder `here` names a folder of the archive; normpath would fold "@loader_path/.." away."""
    way = os.path.relpath(folder, here).replace(os.sep, "/")
    return "@loader_path" if way == "." else "@loader_path/" + way


def bundle(top, tools, arch):
    change = glob.glob(tools + "/cross/bin/%s-apple-darwin*-install_name_tool" % arch)[0]
    lib, source = os.path.join(top, "lib", "bundled"), os.path.join(tools, "target", "lib")
    os.makedirs(lib, exist_ok=True)
    while True:                                                              # libraries need libraries
        have = {name for _folder, _dirs, files in os.walk(top) for name in files}
        want = {os.path.basename(n) for b in binaries(top) for n in b.needs if not n.startswith(SYSTEM)} - have
        if not want:
            break
        for name in sorted(want):
            if not os.path.exists(os.path.join(source, name)):
                sys.exit("%s is needed, but conda-forge's libraries do not have it" % name)
            with open(os.path.join(source, name), "rb") as f, open(os.path.join(lib, name), "wb") as g:
                g.write(thin(f.read(), arch))
            os.chmod(os.path.join(lib, name), 0o755)
            print("bundled", name)
    places = [lib, os.path.join(top, "lib", "elmersolver")]
    for b in list(binaries(top)):
        here = os.path.dirname(b.path)
        for r in b.rpaths:                                                   # one call cannot remove and add the same path
            run(change, "-delete_rpath", r, b.path)
        args = []
        for p in places + [here] * (here not in places):                     # some solver modules use another one
            args += ["-add_rpath", search_path(p, here)]
        for n in b.needs:
            if not n.startswith(SYSTEM + ("@rpath/",)):
                args += ["-change", n, "@rpath/" + os.path.basename(n)]
        if b.own:
            args += ["-id", "@rpath/" + os.path.basename(b.path)]
        run(change, *args, b.path)
        run(os.path.join(tools, "rcodesign", "rcodesign"), "sign", b.path)


def check(top, newest, arch):
    bad, count = [], 0
    for name in os.listdir(os.path.join(top, "lib", "bundled")):
        with open(os.path.join(top, "lib", "bundled", name), "rb") as f:
            if f.read(4) != b"\xcf\xfa\xed\xfe":
                bad.append("%s is not a library for one processor" % name)
    for b in binaries(top):
        count += 1
        name = os.path.relpath(b.path, top)
        if (b.cpu, b.sub & 0xFFFFFF) != CPUS[arch]:
            bad.append("%s is not for %s" % (name, arch))
        if b.minos is None or b.minos > newest:
            bad.append("%s needs macOS %s" % (name, b.minos))
        if not b.signed:
            bad.append("%s is not signed" % name)
        for n in b.needs:
            if n.startswith(SYSTEM):
                if n not in ("/usr/lib/libSystem.B.dylib", "/usr/lib/libc++.1.dylib", "/usr/lib/libc++abi.dylib"):
                    bad.append("%s needs %s" % (name, n))
                continue
            found = [p for r in b.rpaths for p in [os.path.join(r.replace("@loader_path", os.path.dirname(b.path)), n[7:])]
                     if n.startswith("@rpath/") and os.path.exists(p)]
            if not found:
                bad.append("%s does not find %s" % (name, n))
        if any(not r.startswith("@loader_path") for r in b.rpaths):
            bad.append("%s searches outside the archive: %s" % (name, b.rpaths))
    if bad or count < 100:
        sys.exit("\n".join(["::error::%s" % x for x in bad] or ["::error::only %d binaries" % count]))
    print("ok: %d signed %s binaries for macOS %d.%d and newer, complete in themselves" % (count, arch, *newest))


if __name__ == "__main__":
    install, tool_folder, least = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
    arch = sys.argv[4]
    bundle(install, tool_folder, arch)
    check(install, tuple(int(x) for x in least.split(".")), arch)

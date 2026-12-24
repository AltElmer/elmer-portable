"""Checks the ElementAssembly module of an unpacked archive against exact answers (Python's standard library only).

    python test_ElementAssembly.py <Elmer folder> <work folder> [<module path without suffix>]

Chains of springs: a static one with a prescribed displacement and two coupled ends (direct solver), a large one on elastic
ground (conjugate gradients), the lowest frequencies of one with masses (Arpack), buckling with load factors of both signs,
harmonic vibration with damping, free vibration in time, and several static loads at once.
"""
import cmath
import math
import os
import struct
import subprocess
import sys

MAGIC = 20261224
SIF = '''Header
  Mesh DB "." "mesh"
End
Simulation
  Coordinate System = Cartesian 1D
  Simulation Type = Steady State
  Steady State Max Iterations = 1
  Max Output Level = 5
End
Body 1
  Target Bodies(1) = 1
  Equation = 1
End
Equation 1
  Active Solvers(1) = 1
End
Solver 1
  Equation = "Element Assembly"
  Procedure = "%s" "ElementAssemblySolver"
  Variable = -nooutput Unused
  Assembly File = "assembly.bin"
  Result File = "solution.bin"
  Linear System Solver = Direct
  Linear System Direct Method = Umfpack
End
'''


def solve(home, folder, module, rows, const, load, groups, modes=0, ask=0, kind=0, tail=()):
    """rows: per displacement its (unknown, factor) pairs; groups: (dofs per element, one K, one M or None, C, H).
    kind, tail: the other kinds of solution, and what they read after the matrices."""
    os.makedirs(os.path.join(folder, "mesh"), exist_ok=True)
    unknowns = 1 + max(c for r in rows for c, _ in r)
    ptr = [1]
    for r in rows:
        ptr.append(ptr[-1] + len(r))
    col = [c + 1 for r in rows for c, _ in r]
    coef = [f for r in rows for _, f in r]
    with open(os.path.join(folder, "assembly.bin"), "wb") as f:
        def ints(v): f.write(struct.pack("<%di" % len(v), *v))
        def reals(v): f.write(struct.pack("<%dd" % len(v), *v))
        ints([MAGIC, len(rows), unknowns, len(col), len(groups), modes, ask, kind])
        ints(ptr), ints(col), reals(coef), reals(const), reals(load)
        for dofs, K, *more in groups:
            ints([len(dofs), len(dofs[0]), sum(1 << i for i, Q in enumerate(more) if Q is not None), 0])
            ints([d + 1 for e in dofs for d in e])
            reals(K * len(dofs))
            for Q in more:
                if Q is not None:
                    reals(Q * len(dofs))
        for v in tail:
            (ints if isinstance(v[0], int) else reals)(v)
    for name, text in (("header", "2 1 0\n1\n202 1\n"), ("nodes", "1 -1 0 0 0\n2 -1 1 0 0\n"), ("elements", "1 1 202 1 2\n"),
                       ("boundary", "")):
        with open(os.path.join(folder, "mesh", "mesh." + name), "w") as f:
            f.write(text)
    with open(os.path.join(folder, "case.sif"), "w") as f:
        f.write(SIF % module)
    out = os.path.join(folder, "solution.bin")
    if os.path.exists(out):
        os.remove(out)
    exe = next(p for n in ("ElmerSolver.exe", "ElmerSolver", "ElmerSolver_mpi")
               for p in [os.path.join(home, "bin", n)] if os.path.isfile(p))
    env = dict(os.environ, ELMER_HOME=home, OMP_NUM_THREADS="1")
    if os.name == "nt":
        env["PATH"] = os.path.join(home, "bin") + os.pathsep + env.get("PATH", "")
    prefix = os.environ.get("RUN_WITH", "").split()                          # an emulator, for instance
    p = subprocess.run([*prefix, exe, "case.sif"], cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    if p.returncode or not os.path.isfile(out):
        sys.exit("%s\nElmerSolver failed (exit code %s)" % (p.stdout.decode(errors="replace")[-4000:], p.returncode))
    with open(out, "rb") as f:
        kind, count = struct.unpack("<2i", f.read(8))
        blob = f.read()
    return kind, count, struct.unpack("<%dd" % (len(blob) // 8), blob), p.stdout.decode(errors="replace")


def check(what, error, limit):
    print("%-58s error %.1e (allowed %.0e)" % (what, error, limit))
    if not error <= limit:
        sys.exit("the ElementAssembly module gives a wrong answer")


def main():
    home, work = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    module = sys.argv[3].replace("\\", "/") if len(sys.argv) > 3 else "ElementAssembly"
    k = 1000.0
    spring = [k, -k, -k, k]

    n = 400                                                                  # u0 = 0.01, u(n+1) = u(n), 1 N on u1..un
    rows = [[]] + [[(i, 1.0)] for i in range(n)] + [[(n - 1, 1.0)]]
    kind, _, u, _ = solve(home, os.path.join(work, "static"), module, rows, [0.01] + [0.0] * (n + 1), [0.0] + [1.0] * n + [0.0],
                          [([(i, i + 1) for i in range(n + 1)], spring, None)])
    exact = [0.01]
    for i in range(1, n + 1):
        exact.append(exact[-1] + (n - i + 1) / k)
    exact.append(exact[-1])
    assert kind == 1 and len(u) == n + 2
    check("static, prescribed and coupled displacements", max(abs(a - b) for a, b in zip(u, exact)) / exact[-1], 1e-10)

    n = 25000                                                                # above the size where iterations start
    load = [math.sin(0.01 * i) for i in range(n)]
    _, _, u, log = solve(home, os.path.join(work, "large"), module, [[(i, 1.0)] for i in range(n)], [0.0] * n, load,
                         [([(i, i + 1) for i in range(n - 1)], spring, None), ([(i,) for i in range(n)], [1.0], None)])
    left = [u[i] + k * ((u[i] - u[i - 1] if i else 0.0) + (u[i] - u[i + 1] if i < n - 1 else 0.0)) - load[i] for i in range(n)]
    check("static, %d unknowns, balance of forces" % n, math.sqrt(sum(v * v for v in left) / sum(v * v for v in load)), 1e-7)

    n, m, wanted = 600, 2.0, 5
    rows = [[]] + [[(i, 1.0)] for i in range(n)]
    kind, count, v, _ = solve(home, os.path.join(work, "modal"), module, rows, [0.0] * (n + 1), [0.0] * (n + 1),
                              [([(i, i + 1) for i in range(n)], spring, [0.0, 0.0, 0.0, m])], wanted, 2 * wanted)
    assert kind == 2 and count >= wanted
    found = sorted(v[i * (n + 2)] for i in range(count))[:wanted]
    exact = [4 * k / m * math.sin((2 * j + 1) * math.pi / (2 * (2 * n + 1))) ** 2 for j in range(wanted)]
    check("modal, the lowest %d eigenvalues" % wanted, max(abs(a / b - 1) for a, b in zip(found, exact)), 1e-6)
    n, m, wanted = 150, 2.0, 6                                               # two chains; the loads of the second one pull
    rows = [[]] + [[(i, 1.0)] for i in range(n)] + [[]] + [[(n + i, 1.0)] for i in range(n)]
    chains = [([(s + i, s + i + 1) for i in range(n)], spring, [0.0, 0.0, 0.0, q]) for s, q in ((0, m), (n + 1, -m))]
    kind, count, v, _ = solve(home, os.path.join(work, "buckling"), module, rows, [0.0] * (2 * n + 2), [0.0] * (2 * n + 2), chains,
                              wanted, wanted + 4, kind=1)
    assert kind == 3 and count >= wanted
    found = sorted((v[i * (2 * n + 3)] for i in range(count)), key=abs)[:wanted]
    exact = [4 * k / m * math.sin((2 * j + 1) * math.pi / (2 * (2 * n + 1))) ** 2 for j in range(wanted // 2)]
    error = max(abs(a / b - 1) for a, b in zip(sorted(found), sorted(exact + [-x for x in exact])))
    check("buckling, load factors of both signs", error, 1e-8)

    n, m, c, h = 200, 2.0, 3.0, 40.0                                         # u(0) = 0, 1 + 0.5i newton at the end
    omega = [5.0, 30.0]
    rows, nd = [[]] + [[(i, 1.0)] for i in range(n)], n + 1
    kind, count, v, _ = solve(home, os.path.join(work, "harmonic"), module, rows, [0.0] * nd, [0.0] * nd,
                              [([(i, i + 1) for i in range(n)], spring, [0.0, 0.0, 0.0, m], [c, -c, -c, c], [h, -h, -h, h])], kind=2,
                              tail=([2, 1, 0, 0], [0.0] * n + [1.0], [0.0] * nd, omega, [1.0, 1.0], [0.5, 0.5]))
    assert kind == 4 and count == 2
    error = 0.0
    for s, w in enumerate(omega):
        z = k + 1j * (w * c + h)                                             # waves: z (2 u - u' - u'') = m w^2 u, u = A sin(a i)
        a = 2 * cmath.asin(cmath.sqrt(m * w * w / z) / 2)
        amp = (1 + 0.5j) / (z * (cmath.sin(a * n) - cmath.sin(a * (n - 1))) - m * w * w * cmath.sin(a * n))
        want = [amp * cmath.sin(a * i) for i in range(nd)]
        got = [complex(v[2 * nd * s + i], v[2 * nd * s + nd + i]) for i in range(nd)]
        error = max(error, max(abs(x - y) for x, y in zip(got, want)) / max(map(abs, want)))
    check("harmonic, damped waves", error, 1e-9)

    n, m, steps, dt = 100, 2.0, 200, 0.05                                    # the lowest mode vibrates freely
    rows, nd = [[]] + [[(i, 1.0)] for i in range(n)], n + 1
    shape = [math.sin((i * math.pi) / (2 * n + 1)) for i in range(nd)]
    w = 2 * math.sqrt(k / m) * math.sin(math.pi / (2 * (2 * n + 1)))
    turn = 2 * math.atan(w * dt / 2)                                         # what Newmark's rule makes of w dt
    kind, count, v, _ = solve(home, os.path.join(work, "transient"), module, rows, [0.0] * nd, [0.0] * nd,
                              [([(i, i + 1) for i in range(n)], spring, [0.0, 0.0, 0.0, m])], kind=3,
                              tail=([steps, 1, 0, 0], [0.0] * nd, [0.0] * nd, [dt, 0.5, 0.25, 0.0, 0.0], [0.0] * (steps + 1), [1] * steps,
                                    shape, [0.0] * nd, [-w * w * x for x in shape]))
    assert kind == 5 and count == steps
    error = max(abs(v[3 * nd * s + i] - shape[i] * math.cos((s + 1) * turn)) for s in range(steps) for i in range(nd))
    check("transient, %d steps of free vibration" % steps, error, 1e-9)

    kind, count, v, _ = solve(home, os.path.join(work, "several"), module, rows, [0.0] * nd, [0.0] * nd,
                              [([(i, i + 1) for i in range(n)], spring, None)], kind=4,
                              tail=([2, 2, 0, 0], [0.0] * n + [1.0] + [0.0] * nd, [0.0] * nd + [0.1] + [0.0] * n, [2.0, 0.0, 3.0, 1.0]))
    assert kind == 6 and count == 2
    error = max(abs(v[nd * s + i] - (f * i / k + g)) for s, (f, g) in enumerate(((2.0, 0.0), (3.0, 0.1))) for i in range(nd))
    check("static, several loads and moved supports", error, 1e-10)
    print("ok: the ElementAssembly module")


if __name__ == "__main__":
    main()

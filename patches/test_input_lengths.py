"""Long input in the packaged Elmer:  test_input_lengths.py <unpacked archive> <work folder>

Elmer's release copies names and expressions into buffers of a fixed size without checking their length.  The patches in
this folder fix that; here a mesh with long names is converted, and a heat source is an expression just below and just
above the 4095 characters that MATC reads."""
import os
import subprocess
import sys
from pathlib import Path

home, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
exe = ".exe" if (home / "bin/ElmerSolver.exe").is_file() else ""
work.mkdir(parents=True, exist_ok=True)
env = {**os.environ, "ELMER_HOME": str(home), "OMP_NUM_THREADS": "1"}


def run(name, *args):
    r = subprocess.run([str(home / "bin" / (name + exe)), *args], cwd=work, env=env, capture_output=True, encoding="utf-8",
                       stdin=subprocess.DEVNULL, timeout=120)
    return r.returncode, r.stdout + r.stderr


def mesh(name):
    (work / "m.msh").write_text(f"""$MeshFormat
2.2 0 8
$EndMeshFormat
$PhysicalNames
2
1 1 "{name}"
2 2 "body"
$EndPhysicalNames
$Nodes
5
1 0 0 0
2 1 0 0
3 1 1 0
4 0 1 0
5 0.5 0.5 0
$EndNodes
$Elements
5
1 1 2 1 1 4 1
2 2 2 2 1 1 2 5
3 2 2 2 1 2 3 5
4 2 2 2 1 3 4 5
5 2 2 2 1 4 1 5
$EndElements
""")


def heat(source):
    (work / "case.sif").write_text(f"""Header
  Mesh DB "." "m"
End
Simulation
  Max Output Level = 3
  Coordinate System = Cartesian 2D
  Simulation Type = Steady
  Steady State Max Iterations = 1
End
Body 1
  Equation = 1
  Material = 1
  Body Force = 1
End
Equation 1
  Active Solvers(1) = 1
End
Solver 1
  Equation = Heat
  Procedure = "HeatSolve" "HeatSolver"
  Variable = T
  Linear System Solver = Direct
  Linear System Direct Method = Banded
  Nonlinear System Max Iterations = 1
End
Solver 2
  Exec Solver = After All
  Equation = Save
  Procedure = "SaveData" "SaveScalars"
  Filename = "out.dat"
  Variable 1 = T
  Operator 1 = max
End
Material 1
  Density = 1
  Heat Conductivity = 1
End
Body Force 1
  Heat Source = Variable Coordinate 1
    Real MATC "{source}"
End
Boundary Condition 1
  Target Boundaries(1) = 1
  T = Real 0
End
""")
    (work / "out.dat").unlink(missing_ok=True)
    code, log = run("ElmerSolver", "case.sif")
    out = work / "out.dat"
    return code, log, float(out.read_text().split()[-1]) if out.is_file() else None


for n in (60, 100, 200, 400, 550):                              # up to 50 characters fitted
    mesh("b" * n)
    (work / "m/mesh.names").unlink(missing_ok=True)
    code, log = run("ElmerGrid", "14", "2", "m.msh", "-autoclean")
    names = work / "m/mesh.names"
    assert code == 0 and names.is_file() and "$ " + "b" * n + " " in names.read_text(), (n, code, log[-800:])
print("ok: ElmerGrid keeps names of 60 to 550 characters")

short = heat("1+tx+5*tx")
assert short[2] is not None and short[2] > 0, short[1][-1500:]
longest = heat("1+tx" + "+0" * 2043 + "+5*tx")                  # 4095 characters
assert longest[2] == short[2], (longest[2], short[2], longest[1][-800:])
for zeros in (2044, 2046, 16000):
    code, log, value = heat("1+tx" + "+0" * zeros + "+5*tx")
    assert code != 0 and value is None and "is too long, the limit is 4095" in log, (zeros, code, value, log[-800:])
print("ok: ElmerSolver calculates with 4095 characters and refuses more")

for n in (10, 600, 3000):                                       # an error message had room for 512 characters
    code, log, value = heat("1+" + "a" * n)                     # ElmerSolver takes results of up to 2047 from MATC
    message = f"Undeclared identifier: [{'a' * n}]." if n < 2000 else "MATC result too long"
    assert code == 1 and value is None and message in log, (n, code, value, log[-800:])
print("ok: ElmerSolver names what it does not know, and does not report success")

code, log = run("matc")
assert code == 0, log[-300:]
print("ok: matc ends with its input")

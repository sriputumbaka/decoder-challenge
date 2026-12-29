"""A surface-code stability experiment, for issue #281. A prototype: nothing in the suite reads it.

A memory experiment asks whether a logical qubit survives in space. A stability experiment asks whether the code can
tell the value of a product of checks over time (Gidney, "Stability Experiments: The Overlooked Dual of Memory
Experiments", arXiv:2204.13834). It is what lattice surgery relies on when it reads a joint logical measurement.

The patch is `size` by `size` data qubits, `size` even, with weight-two checks of one type, the `basis`, on all four
sides. It holds no logical qubit. Every data qubit is in exactly two checks of that type, so their product is always
+1, though each outcome alone is random. The observable is that product in the first round. Data qubits are prepared
and measured in the other basis, which says nothing about these checks. Misreading one of them in every round
therefore goes unseen and flips the observable, and nothing shorter does: the distance is the number of rounds. An
error chain in space cannot do it, because no side of the patch absorbs one.

A round and its noise are those of the suite's own surface-code circuits, in the form of suite/transversal_cnot.py:
the X checks and then the Z checks, each with a layer of ancilla resets, four CX layers and a readout, and after each
layer a flip on every reset and measurement, DEPOLARIZE2 on every CX and DEPOLARIZE1 on every idle data qubit.

Every detector has the coordinates (x, y, round, c), with c = 0 for an X check and 1 for a Z check.
"""

import pathlib
import sys

import stim

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "suite"))
from transversal_cnot import ORDER  # noqa: E402  the data qubits of a check, in the order of its CX layers


def layout(size, basis):
    """{"X": checks, "Z": checks}, each check the (row, column) of its top left corner, which can lie outside."""
    inner, outer = range(size - 1), range(-1, size)
    sides = [(r, c) for r in outer for c in outer
             if (r + c) % 2 and (r in inner or c in inner)]  # leaves out the four corners of the plane
    bulk = [(r, c) for r in inner for c in inner if (r + c) % 2 == 0]
    return {basis: sides, "Z" if basis == "X" else "X": bulk}


def stability(basis, p, size, rounds):
    """The circuit whose observable is the product of the checks of type `basis`, X or Z, at uniform noise rate p."""
    if basis not in ("X", "Z") or size < 2 or size % 2 or rounds < 2:
        raise ValueError("a stability experiment needs basis X or Z, an even size of 2 or more, and 2 rounds or more")
    checks = layout(size, basis)
    data = [("D", (r, c)) for r in range(size) for c in range(size)]
    ancillas = {kind: [(kind, t) for t in checks[kind]] for kind in "XZ"}
    index = {q: i for i, q in enumerate(data + ancillas["X"] + ancillas["Z"])}
    c, records = stim.Circuit(), {}
    for (kind, (row, col)), i in index.items():
        half = 0 if kind == "D" else 0.5
        c.append("QUBIT_COORDS", [i], (col + half, row + half))

    def layer(gate, qubits, r=None):
        targets = [index[q] for q in qubits]
        if len(c) > len(index):
            c.append("TICK")
        if gate in ("M", "MX"):
            c.append(gate, targets, p)
            records.update({(q, r): len(records) + i for i, q in enumerate(qubits)})
        else:
            c.append(gate, targets)
            c.append({"R": "X_ERROR", "RX": "Z_ERROR", "CX": "DEPOLARIZE2"}[gate], targets, p)
        idle = sorted({index[q] for q in data} - set(targets))
        if idle:
            c.append("DEPOLARIZE1", idle, p)

    def support(q):
        kind, (row, col) = q
        places = [(row + i, col + j) for i, j in ORDER[kind]]
        return [("D", (i, j)) if 0 <= i < size and 0 <= j < size else None for i, j in places]

    def annotate(name, keys, arg):
        c.append(name, [stim.target_rec(records[k] - len(records)) for k in keys], arg)

    def detector(q, r, keys):
        kind, (row, col) = q
        annotate("DETECTOR", keys, (col + 0.5, row + 0.5, r, int(kind == "Z")))

    other = "Z" if basis == "X" else "X"
    layer("R" if other == "Z" else "RX", data)
    for r in range(rounds):
        for kind, prepare, measure in (("X", "RX", "MX"), ("Z", "R", "M")):
            layer(prepare, ancillas[kind])
            for i in range(4):
                pairs = [(q, support(q)[i]) for q in ancillas[kind] if support(q)[i]]
                layer("CX", [x for a, q in pairs for x in ((a, q) if kind == "X" else (q, a))])
            layer(measure, ancillas[kind], r)
        for q in ancillas["X"] + ancillas["Z"]:
            if r:
                detector(q, r, [(q, r - 1), (q, r)])
            elif q[0] == other:  # known from the preparation
                detector(q, r, [(q, r)])
        if r == 0:
            annotate("OBSERVABLE_INCLUDE", [(q, 0) for q in ancillas[basis]], 0)
    layer("M" if other == "Z" else "MX", data, rounds)
    for q in ancillas[other]:
        detector(q, rounds, [(q, rounds - 1), *((x, rounds) for x in support(q) if x)])
    return c

"""The XZZX rotated surface code, for suite/build.py (issue #287).

The circuit is stim's rotated surface-code memory with a Hadamard absorbed on every second data qubit, the ones of
one checkerboard colour. A CX that touches such a qubit becomes a CZ, XCX or XCZ, and the qubit is prepared and read
out in the other basis. Every bulk check then measures X on two opposite corners and Z on the other two. This is the
code of Bonilla Ataides, Tuckett, Bartlett, Flammia and Brown, "The XZZX surface code" (arXiv:2009.07851).

Under the suite's uniform noise nothing changes: the error model is that of the rotated code. The two differ once
one Pauli is likelier than the others, as in the `biased` recipe of suite/build.py, which puts the noise on this
circuit's own gates. A Z error on a data qubit then sets off checks along one diagonal, whichever its colour.

The biased noise is on all gates alike. Hardware may not keep a bias through every gate, and a CX or XCX turns some
Z errors into others partway through: the recipe models neither.

`basis` is that of stim's circuit. The logical operator read out is a product of X on one colour and Z on the other.
"""

import stim

# What each operation on a data qubit becomes under the Hadamard, and each CX by whether its (control, target) has one.
SWAP = {"R": "RX", "RX": "R", "M": "MX", "MX": "M", "X_ERROR": "Z_ERROR", "Z_ERROR": "X_ERROR"}
GATE = {(False, False): "CX", (False, True): "CZ", (True, False): "XCX", (True, True): "XCZ"}
KEPT = {"DETECTOR", "OBSERVABLE_INCLUDE", "QUBIT_COORDS", "SHIFT_COORDS", "TICK", "DEPOLARIZE1", "DEPOLARIZE2"}


def turned(circuit):
    """The data qubits that carry a Hadamard. Stim puts data qubits at odd coordinates and ancillas at even ones."""
    return {q for q, (x, y) in circuit.get_final_qubit_coordinates().items() if x % 2 == 1 and (x + y) % 4 == 0}


def memory(basis, p, distance, rounds):
    """The memory circuit from stim's one in `basis`, X or Z, with the uniform noise at rate p."""
    if distance < 3 or distance % 2 == 0 or rounds < 1:
        raise ValueError("the XZZX code needs an odd distance of 3 or more, and a round or more")
    circuit = stim.Circuit.generated(
        f"surface_code:rotated_memory_{basis.lower()}", distance=distance, rounds=rounds,
        after_clifford_depolarization=p, before_round_data_depolarization=p, before_measure_flip_probability=p,
        after_reset_flip_probability=p)
    had, out = turned(circuit), stim.Circuit()
    for inst in circuit.flattened():
        qubits, args = [t.value for t in inst.targets_copy()], inst.gate_args_copy()
        if inst.name in KEPT or had.isdisjoint(qubits):
            out.append(inst)
        elif inst.name == "CX":
            for a, b in zip(qubits[::2], qubits[1::2]):
                out.append(GATE[a in had, b in had], [a, b])
        elif inst.name in SWAP:
            for q in qubits:
                out.append(SWAP[inst.name] if q in had else inst.name, [q], args)
        else:
            raise ValueError(f"no rule for {inst.name} on a data qubit")
    return out

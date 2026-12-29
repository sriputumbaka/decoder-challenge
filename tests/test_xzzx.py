"""suite/xzzx.py: the XZZX surface code, for a task with biased noise after v0.2 (issue #287).

The task is not in suite/reported.json: every task there is decoded from suite version 0.2 on, and the file has no
way to hold one for a later version. PROPOSED is the entry it would get, so that what is tested is what would go in."""

import hashlib
import json
import pathlib
import sys

import numpy as np
import pymatching
import pytest
import stim

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "evaluator"))
import reported  # noqa: E402
from test_suite_build import build  # noqa: E402  (puts suite/ on the path)

import xzzx  # noqa: E402

# Provisional, all three: test runs at p = 0.005 and 0.007 decide the rate, and the shots follow from it.
RATE, BIAS, SHOTS = 0.005, 10, 3000
PROPOSED = {
    "name": "xzzx-biased.49-1-7",
    "about": "The XZZX surface code under noise that favours Z errors ten to one on gates and idle qubits.",
    "track": "surface-memory", "code": "49-1-7", "p": RATE, "shots_per_basis": SHOTS,
    "bases": {b: {"source": {"generator": f"xzzx:memory_{b.lower()}", "distance": 7, "rounds": 7}} for b in "XZ"},
    "noise": {"model": "biased", "bias": BIAS,
              "rates": {"gate1": 1, "gate2": 1, "reset": 1, "measure": 1, "idle": 1, "idle_readout": 0}},
    "dem_options": {"approximate_disjoint_errors": True}}
# The text of the proposed task's circuits at the reference rate. It does not depend on RATE or BIAS.
SOURCE = {"X": "2ac2e677a634dc5b846ed68816937c34d5de9cc6aef6ff190fea5ea71e3f7f61",
          "Z": "9625f10174bb06b1ca5742d5206ce144449f70db29f5666d42b9d886bb9415be"}


def css(basis, d, rounds):
    return build.GENERATORS[f"stim:surface_code:rotated_memory_{basis.lower()}"][1](distance=d, rounds=rounds)


def model(circuit, bias=BIAS, p=RATE, decompose=True):
    noisy = build.noisy(circuit, p, {**PROPOSED["noise"], "bias": bias})
    return noisy, noisy.detector_error_model(decompose_errors=decompose, approximate_disjoint_errors=True)


def errors(dem):
    """{(detectors, observables): probability} of the model's errors, with any decomposition undone."""
    out = {}
    for e in dem.flattened():
        if e.type == "error":
            dets, obs = set(), set()
            for t in e.targets_copy():
                if not t.is_separator():
                    (dets if t.is_relative_detector_id() else obs).__ixor__({t.val})
            out[frozenset(dets), frozenset(obs)] = e.args_copy()[0]
    return out


def ancillas(circuit):
    """{ancilla: whether stim measures an X check with it}: those are the ones it puts a Hadamard on."""
    all_, x = set(), set()
    for inst in circuit.flattened():
        if inst.name in ("MR", "H"):
            (all_ if inst.name == "MR" else x).update(t.value for t in inst.targets_copy())
    return {a: a in x for a in all_}


def checks(circuit):
    """{ancilla: {(dx, dy): Pauli}}: what each ancilla measures on its data qubits, read off one round's gates."""
    at, kinds = circuit.get_final_qubit_coordinates(), ancillas(circuit)
    on = {"CX": "ZX", "CZ": "ZZ", "XCX": "XX", "XCZ": "XZ"}  # the Pauli each gate couples to, on its first and second qubit
    out = {a: {} for a in kinds}
    for inst in circuit.flattened():
        if inst.name == "MR":
            return out
        if inst.name in on:
            qubits = [t.value for t in inst.targets_copy()]
            for pair in zip(qubits[::2], qubits[1::2]):
                i = 0 if pair[0] in kinds else 1
                a, q = pair[i], pair[1 - i]
                out[a][tuple(int(v - w) for v, w in zip(at[q], at[a]))] = on[inst.name][1 - i]
    raise AssertionError("no readout")


@pytest.mark.parametrize("basis", ["X", "Z"])
@pytest.mark.parametrize("d", [3, 5, 7])
def test_every_check_is_x_on_one_diagonal_and_z_on_the_other(basis, d):
    want = {(-1, -1): "Z", (1, -1): "X", (-1, 1): "X", (1, 1): "Z"}
    found = checks(xzzx.memory(basis, build.P_REF, d, d))
    assert len(found) == d * d - 1 and sorted({len(c) for c in found.values()}) == [2, 4]
    assert all(pauli == want[place] for check in found.values() for place, pauli in check.items())
    # The same reading finds the CSS code's checks, each of one Pauli.
    assert all(len(set(check.values())) == 1 for check in checks(css(basis, d, d)).values())


@pytest.mark.parametrize("basis", ["X", "Z"])
def test_uniform_noise_gives_the_rotated_codes_own_model_and_biased_noise_does_not(basis):
    ours, known = xzzx.memory(basis, build.P_REF, 5, 5), css(basis, 5, 5)
    build.rescale(ours, 0.002)  # the reference recipe, or this refuses it
    a, b = errors(ours.detector_error_model()), errors(known.detector_error_model())
    assert a.keys() == b.keys() and all(a[k] == pytest.approx(b[k], rel=1e-9) for k in a)
    a, b = errors(model(ours)[1]), errors(model(known)[1])
    assert a.keys() == b.keys() and max(a[k] / b[k] for k in a) > 2  # the same errors at other rates


@pytest.mark.parametrize("basis", ["X", "Z"])
@pytest.mark.parametrize("d", [3, 5, 7])
def test_the_circuit_distance_is_exactly_the_codes(basis, d):
    """Exact, under the biased noise. As the detectors of the checks that see the logical error have it, every error
    flips two of them at most, so the shortest path there is a lower bound: hiding detectors never makes a logical
    error longer. The path that stim finds among the full model's own errors is one of that length."""
    circuit = xzzx.memory(basis, build.P_REF, d, d)
    noisy, dem = model(circuit, decompose=False)
    kinds = ancillas(circuit)
    at = {tuple(xy): kinds[q] for q, xy in circuit.get_final_qubit_coordinates().items() if q in kinds}
    seen = {i for i, (x, y, _) in noisy.get_detector_coordinates().items() if at[x, y] == (basis == "X")}
    assert len(seen) == (d * d - 1) // 2 * (d + 1)
    projected = {(frozenset(dets & seen), obs) for dets, obs in errors(dem)} - {(frozenset(), frozenset())}
    assert max(len(dets) for dets, _ in projected) == 2
    lines = [" ".join(["error(0.001)", *(f"D{i}" for i in sorted(dets)), *(f"L{i}" for i in obs)]) for dets, obs in projected]
    assert len(stim.DetectorErrorModel("\n".join(lines)).shortest_graphlike_error(ignore_ungraphlike_errors=False)) == d
    assert len(dem.shortest_graphlike_error(ignore_ungraphlike_errors=True)) == d


@pytest.mark.parametrize("ours", [True, False])
def test_a_z_error_sets_off_checks_on_one_diagonal_in_this_code_only(ours):
    circuit = (xzzx.memory("X", build.P_REF, 7, 3) if ours else css("X", 7, 3)).without_noise()
    at = circuit.get_final_qubit_coordinates()
    cut = [i for i, inst in enumerate(circuit) if inst.name == "MR"][0] + 1  # between two rounds
    directions = set()
    for q, (x, y) in at.items():
        if x % 2 and 3 <= x <= 11 and 3 <= y <= 11:
            faulty = circuit[:cut] + stim.Circuit(f"Z_ERROR(1) {q}") + circuit[cut:]
            dets = faulty.compile_detector_sampler().sample(1)[0]
            (x1, y1, *_), (x2, y2, *_) = (faulty.get_detector_coordinates()[i] for i in np.flatnonzero(dets))
            directions.add((x2 - x1) * (y2 - y1) > 0)
    assert len(directions) == (1 if ours else 2)


@pytest.mark.parametrize("basis", ["X", "Z"])
def test_the_proposed_task_builds_the_same_bytes_twice_and_passes_emlint(basis, tmp_path, monkeypatch):
    reported.check(PROPOSED)
    task = next(nominal for nominal, _ in reported.models(PROPOSED) if nominal["basis"] == basis)
    built, files = [], []
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(build, "TASKS", tmp_path / name)
        built.append(build.build(None, tasks=[task])["tasks"][task["id"]])
        files.append([(tmp_path / name / f"{task['id']}.{ext}").read_bytes() for ext in ("stim", "dem")])
    entry = built[0]
    assert built[1] == entry and files[1] == files[0]
    assert [hashlib.sha256(f).hexdigest() for f in files[0]] == [entry["circuit_sha256"], entry["dem_sha256"]]
    assert entry["source_sha256"] == SOURCE[basis]
    assert (entry["detectors"], entry["observables"]) == (336, 1)  # as surface-memory.49-1-7
    lint = entry["emlint"]
    ranked = json.loads(reported.SUITE_MANIFEST.read_text())["tasks"][f"surface-memory.49-1-7-{basis.lower()}-p0.002"]
    # Every outcome is that of the ranked surface code: one finding at level info, on decomposed models, and one
    # check that emlint skips.
    assert {k: v for k, v in lint.items() if k != "dem_options"} == {
        k: v for k, v in ranked["emlint"].items() if k != "dem_options"}
    assert entry["emlint_provisional"] == ranked["emlint_provisional"]
    assert set(lint["circuit"].values()) == {"pass", "skipped", "fail (info)"}


def failures(circuit, bias, p, shots):
    noisy, dem = model(circuit, bias, p)
    dets, obs = noisy.compile_detector_sampler(seed=5).sample(shots, separate_observables=True)
    return int((pymatching.Matching.from_detector_error_model(dem).decode_batch(dets) != obs).any(axis=1).sum())


def test_it_beats_the_css_code_where_the_likely_errors_hurt_that_code():
    """Same size, noise and decoder. The margins are wide of what 10,000 shots can blur: about 9% against 1.3%."""
    x = {name: failures(c, 10, 0.005, 10_000) for name, c in
         (("xzzx", xzzx.memory("X", build.P_REF, 7, 7)), ("css", css("X", 7, 7)))}
    assert 3 * x["xzzx"] < x["css"]
    # The price is in the other basis, which the likely errors leave alone in the CSS code.
    z = {name: failures(c, 10, 0.007, 10_000) for name, c in
         (("xzzx", xzzx.memory("Z", build.P_REF, 7, 7)), ("css", css("Z", 7, 7)))}
    assert z["xzzx"] > 3 * z["css"]


@pytest.mark.parametrize("d, rounds", [(4, 4), (1, 3), (5, 0)])
def test_a_size_it_cannot_make_is_refused(d, rounds):
    with pytest.raises(ValueError, match="odd distance"):
        xzzx.memory("Z", 0.001, distance=d, rounds=rounds)


def test_an_operation_it_does_not_know_is_refused(monkeypatch):
    monkeypatch.setattr(xzzx, "SWAP", {k: v for k, v in xzzx.SWAP.items() if k != "M"})
    with pytest.raises(ValueError, match="no rule for M"):
        xzzx.memory("Z", 0.001, distance=3, rounds=2)

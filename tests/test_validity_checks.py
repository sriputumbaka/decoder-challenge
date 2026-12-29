"""The validity checks (evaluate.py checks) test an entry on what it declares.

Each test runs the real command on a small decoder written here, without a container: these decoders
are trusted. TABLE looks a syndrome up among the model's single faults, so it is right on nearly all of
them at no cost, and it stands in for a sound decoder.
"""

import importlib.util
import json
import pathlib
import sys

import numpy as np
import pytest
import stim

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evaluator"))
sys.path.insert(0, str(ROOT / "runner"))
import categories  # noqa: E402
import evaluate  # noqa: E402
import known_answer  # noqa: E402
import sandbox  # noqa: E402

SUITE = json.loads((ROOT / "suite" / "suite.json").read_text())
MANIFEST = json.loads((ROOT / "suite" / "tasks" / "MANIFEST.json").read_text())["tasks"]
QLDPC = ["qldpc-memory.72-12-6", "qldpc-memory.56-6-7", "qldpc-memory.48-4-7"]
SURFACE = "surface-memory.49-1-7"

TABLE = '''
import numpy as np
import sinter


class Compiled(sinter.CompiledDecoder):
    def __init__(self, dem, broken):
        nd, self.no, self.table = dem.num_detectors, dem.num_observables, {}
        for inst in dem.flattened():
            if inst.type == "error" and not broken:
                d, o = np.zeros(nd, np.uint8), np.zeros(self.no, np.uint8)
                for t in inst.targets_copy():
                    if t.is_relative_detector_id():
                        d[t.val] ^= 1
                    elif t.is_logical_observable_id():
                        o[t.val] ^= 1
                key, p = np.packbits(d, bitorder="little").tobytes(), inst.args_copy()[0]
                if p > self.table.get(key, (0, None))[0]:
                    self.table[key] = (p, o)

    def decode_shots_bit_packed(self, *, bit_packed_detection_event_data):
        none = (0, np.zeros(self.no, np.uint8))
        out = [self.table.get(s.tobytes(), none)[1] for s in bit_packed_detection_event_data]
        return np.packbits(np.array(out, np.uint8), axis=1, bitorder="little")


class Table(sinter.Decoder):
    """READS and BROKEN hold (detectors, observables) of models: it raises on one outside READS, and predicts
    no flip on one in BROKEN."""

    def compile_decoder_for_dem(self, *, dem):
        size = (dem.num_detectors, dem.num_observables)
        if READS is not None and size not in READS:
            raise ValueError(f"this decoder has no weights for a model of size {size}")
        return Compiled(dem, size in BROKEN)


decoder = Table()
'''


def size(task):
    e = next(e for t, e in MANIFEST.items() if t.startswith(task + "-"))
    return (e["detectors"], e["observables"])


def checks(tmp, tasks, regime, reads=None, broken=(), flag=True):
    """(exit code, checks.json) of the checks on a table decoder that reads and breaks on the named codes."""
    sub = tmp / "sub"
    sub.mkdir()
    (sub / "decoder.py").write_text(f"READS = {None if reads is None else [size(t) for t in reads]}\n"
                                    f"BROKEN = {[size(t) for t in broken]}\n{TABLE}")
    (sub / "submission.json").write_text(json.dumps({"task_ids": [f"{t}@0.1.0" for t in tasks]}))
    code = evaluate.main(["checks", "--submission", str(sub), "--decoder", "decoder:decoder", "--regime", regime,
                          "--image", sandbox.UNSANDBOXED, "--out", str(tmp / "out"),
                          *(["--tasks", *tasks] if flag else [])])
    return code, json.loads((tmp / "out" / "checks.json").read_text())


def test_an_instance_specific_qldpc_decoder_need_not_decode_the_surface_code(tmp_path):
    code, rec = checks(tmp_path, QLDPC[:1], "instance_specific", reads=QLDPC[:1])
    assert code == 0 and rec["passed"]
    gate = rec["checks"]["known_answer"]
    assert list(gate["tasks"]) == QLDPC[:1] and "bases" not in gate  # [[25,1,5]] was never run
    assert set(gate["tasks"][QLDPC[0]]["bases"]) == {"x", "z"}
    assert set(rec["checks"]) == {"known_answer", "smoke"}  # the out-of-suite checks are for general entries


@pytest.mark.parametrize("task", [QLDPC[2], SURFACE])
def test_an_instance_specific_entry_is_checked_on_no_code_it_does_not_declare(tmp_path, task):
    # The decoder raises on any other model, the smoke check's usual one included.
    code, rec = checks(tmp_path, [task], "instance_specific", reads=[task])
    assert code == 0, rec["checks"]
    assert rec["checks"]["smoke"]["task"].startswith(task + "-z-")


def test_an_instance_specific_entry_that_cannot_decode_a_declared_task_fails(tmp_path):
    code, rec = checks(tmp_path, QLDPC[:2], "instance_specific", broken=QLDPC[1:2])
    gate = rec["checks"]["known_answer"]
    assert code == 1 and not gate["passed"] and QLDPC[1] in gate["reason"]
    assert gate["tasks"][QLDPC[0]]["passed"] and not gate["tasks"][QLDPC[1]]["passed"]


def test_a_broken_qldpc_decoder_with_a_surface_fallback_fails(tmp_path):
    code, rec = checks(tmp_path, QLDPC, "general", broken=QLDPC)
    gate = rec["checks"]["known_answer"]
    assert code == 1 and not rec["passed"] and not gate["passed"]
    assert all(b["passed"] for b in gate["bases"].values())  # the gate before this one: [[25,1,5]] alone
    for task in QLDPC:
        for b in gate["tasks"][task]["bases"].values():
            assert b["fraction_correct"] == {"no_flip": 1.0, "flip": 0.0} and not b["passed"]


def test_a_general_qldpc_entry_that_only_reads_the_tasks_fails_out_of_suite(tmp_path):
    # Right on every ranked qLDPC task and on every surface code, wrong on a qLDPC code in no task.
    code, rec = checks(tmp_path, QLDPC, "general", broken=["qldpc-memory.30-4-6"])
    assert code == 1
    assert {k: v["passed"] for k, v in rec["checks"].items()} == {
        "known_answer": True, "smoke": True, "unseen_model": True, "out_of_suite_qldpc": False}


def test_a_sound_general_qldpc_entry_passes_with_its_tasks_read_from_submission_json(tmp_path):
    code, rec = checks(tmp_path, QLDPC, "general", flag=False)
    assert code == 0 and rec["tasks"] == QLDPC and rec["tracks"] == ["qldpc-memory"]
    assert rec["checks"]["out_of_suite_qldpc"]["model"] == "qldpc-memory.30-4-6"


def test_a_general_surface_entry_is_asked_what_it_was_asked_before(tmp_path):
    code, rec = checks(tmp_path, [SURFACE], "general")
    assert code == 0 and set(rec["checks"]) == {"known_answer", "smoke", "unseen_model"}
    assert set(rec["checks"]["known_answer"]) == {"passed", "wall_seconds", "bases", "bar"}
    assert rec["checks"]["smoke"]["task"] == SUITE["surface_smoke_task"]


@pytest.mark.parametrize("tasks, reason", [(["qldpc-memory.30-4-6"], "unknown tasks"), ([], "declares no task")])
def test_undeclared_or_unknown_tasks_stop_the_checks(tmp_path, tasks, reason):
    with pytest.raises(SystemExit, match=reason):
        checks(tmp_path, tasks, "general", flag=False)


def test_a_submission_without_declared_tasks_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="pass --tasks"):
        evaluate.main(["checks", "--submission", str(tmp_path), "--decoder", "d:d", "--regime", "general",
                       "--image", sandbox.UNSANDBOXED, "--out", str(tmp_path)])


# ---------------------------------------------------------------- from suite version 0.2: sampled groups pooled

def sampled_checks(monkeypatch, version, misses, tasks=QLDPC, regime="instance_specific"):
    """known_answer_check for a decoder that misses `misses[task, basis, group]` of the sampled faults."""
    monkeypatch.setattr(evaluate, "suite", lambda: {**SUITE, "version": version})

    class Run:
        def run(self, submission, decoder, models, dets, cap):
            preds = {}
            for b, text in models.items():
                tid = next(t for t in MANIFEST if t.split("-")[-2] == b and evaluate.model_text(t) == text)
                _, o = known_answer.single_fault_shots(stim.DetectorErrorModel(text))
                if len(o) != len(dets[b]) - 1:
                    o = o[known_answer.sample_faults(o, 50, 1)]
                pred, task = o.copy(), tid.rsplit("-", 2)[0]
                for group, mask in (("no_flip", ~o.any(axis=1)), ("flip", o.any(axis=1))):
                    pred[np.flatnonzero(mask)[:misses.get((task, b, group), 0)], 0] ^= True
                preds[b] = np.vstack([np.zeros((1, o.shape[1]), bool), pred])
            return {"preds": preds, "wall_seconds": 1.0, "error": None}
    args = type("A", (), {"regime": regime, "check_seed": 1, "submission": None, "decoder": None})
    return evaluate.known_answer_check(Run(), evaluate.suite(), args, list(tasks))


GROUPS = [(t, b, g) for t in QLDPC for b in "xz" for g in ("no_flip", "flip")]


@pytest.mark.parametrize("version, misses, passed", [
    ("0.1.0", dict.fromkeys(GROUPS, 1), True), ("0.1.0", {GROUPS[0]: 2}, False),
    ("0.2.0", dict.fromkeys(GROUPS, 1), True), ("0.2.0", {GROUPS[0]: 5}, True), ("0.2.0", {GROUPS[0]: 6}, False),
    ("0.2.0", dict.fromkeys(GROUPS[:4], 3), True), ("0.2.0", {**dict.fromkeys(GROUPS[:4], 3), GROUPS[4]: 1}, False)])
def test_from_0_2_the_sampled_groups_are_judged_together(monkeypatch, version, misses, passed):
    gate = sampled_checks(monkeypatch, version, misses)
    assert gate["passed"] is passed
    assert ("pooled" in gate) is (version == "0.2.0") is ("single_faults" in gate["tasks"][QLDPC[0]])
    if version == "0.2.0":  # 12 groups of 50, so 12 misses in all
        n = 600 - sum(misses.values())
        assert gate["pooled"] == {"qldpc-memory": {"correct": n, "faults": 600, "passed": n >= 588}}
    assert bool(gate.get("reason")) is not passed


def test_from_0_2_no_track_makes_up_for_another_and_one_answer_for_all_still_fails(monkeypatch):
    # Six misses are 97% of the surface task's 200 faults, and under 98% of the 800 faults of both tracks.
    gate = sampled_checks(monkeypatch, "0.2.0", {(SURFACE, b, "flip"): 3 for b in "xz"}, [*QLDPC, SURFACE])
    assert not gate["passed"] and gate["pooled"]["qldpc-memory"]["passed"] and "surface-memory" in gate["reason"]
    gate = sampled_checks(monkeypatch, "0.2.0", {(t, b, "flip"): 50 for t in QLDPC for b in "xz"})
    assert not gate["passed"] and not any(g["passed"] for g in gate["tasks"].values())


def test_from_0_2_the_check_on_every_fault_keeps_its_bar(monkeypatch):
    known = SUITE["known_answer_tasks"][0].rsplit("-", 2)[0]
    gate = sampled_checks(monkeypatch, "0.2.0", {(known, "x", "flip"): 100}, regime="general")
    assert not gate["bases"]["x"]["passed"] and not gate["passed"] and gate["pooled"]["qldpc-memory"]["passed"]
    assert "single_faults" not in gate


@pytest.mark.parametrize("correct, passed", [(196, True), (195, False)])
def test_from_0_2_the_out_of_suite_code_needs_the_bar_on_its_own(tmp_path, monkeypatch, correct, passed):
    real, s = evaluate.single_fault_gate, {**SUITE, "version": "0.2.0"}
    monkeypatch.setattr(evaluate, "suite", lambda: s)

    def gate(run, args, tids, *a):
        g = real(run, args, tids, *a)
        if tids == SUITE["out_of_suite_tasks"]:
            assert g["passed"] and g["single_faults"]["faults"] == 200
            g["single_faults"]["correct"] = correct
        return g
    monkeypatch.setattr(evaluate, "single_fault_gate", gate)
    code, rec = checks(tmp_path, QLDPC[:1], "general")
    assert rec["checks"]["out_of_suite_qldpc"]["passed"] is passed and code == (0 if passed else 1)


# ---------------------------------------------------------------- the color-memory track, from suite version 0.2

COLOR, SMALL = "color-memory.37-1-7", "color-memory.19-1-5"
SIZES = {COLOR: (252, 1), SMALL: (90, 1)}


@pytest.fixture(scope="module")
def color_models(tmp_path_factory):
    """The color codes' circuits and models, built here, next to the other tasks'."""
    spec = importlib.util.spec_from_file_location("suite_build", ROOT / "suite" / "build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    build.TASKS = tmp_path_factory.mktemp("tasks")
    build.build(None, check_lint=False, tasks=[t for t in SUITE["tasks"] if t["track"] == "color-memory"])
    pinned = json.loads((ROOT / "suite" / "tasks" / "MANIFEST.json").read_text())["tasks"]
    for path in build.TASKS.glob("*.dem"):
        assert build.sha256(path.read_text()) == pinned[path.stem]["dem_sha256"]
    for path in (ROOT / "suite" / "tasks").glob("*"):
        if path.suffix in (".stim", ".dem") and not (build.TASKS / path.name).exists():
            (build.TASKS / path.name).symlink_to(path)
    return build.TASKS


@pytest.fixture
def color_suite(monkeypatch, color_models):
    monkeypatch.setattr(evaluate, "check_manifest", lambda: None)
    monkeypatch.setattr(evaluate, "TASKS", color_models)
    monkeypatch.setitem(globals(), "size", lambda t, was=size: SIZES.get(t) or was(t))


def test_a_general_decoder_that_reads_only_color_codes_is_valid(tmp_path, color_suite):
    # It raises on every other model: no surface code and no [[30,4,6]] is asked of it (issue #278).
    code, rec = checks(tmp_path, [COLOR, f"{COLOR}.1x"], "general", reads=[COLOR, SMALL])
    assert code == 0, rec["checks"]
    assert set(rec["checks"]) == {"known_answer", "smoke", "out_of_suite_color"} and rec["tracks"] == ["color-memory"]
    assert rec["checks"]["out_of_suite_color"]["model"] == SMALL
    assert rec["checks"]["out_of_suite_color"]["single_faults"] == {"correct": 200, "faults": 200}
    assert list(rec["checks"]["known_answer"]["tasks"]) == [COLOR] and "bases" not in rec["checks"]["known_answer"]
    assert rec["checks"]["smoke"]["task"] == f"{COLOR}-z-p0.003"


@pytest.mark.parametrize("broken, failed", [(SMALL, "out_of_suite_color"), (COLOR, "known_answer")])
def test_a_general_color_entry_must_decode_the_task_and_the_smaller_code(tmp_path, color_suite, broken, failed):
    code, rec = checks(tmp_path, [COLOR], "general", broken=[broken])
    assert code == 1 and [k for k, v in rec["checks"].items() if not v["passed"]] == [failed]


def test_an_instance_specific_color_entry_is_checked_on_its_task_only(tmp_path, color_suite):
    code, rec = checks(tmp_path, [COLOR], "instance_specific", reads=[COLOR])
    assert code == 0 and set(rec["checks"]) == {"known_answer", "smoke"}


def test_a_general_entry_on_the_color_code_and_another_track_gets_every_check(tmp_path, color_suite):
    code, rec = checks(tmp_path, [COLOR, QLDPC[2]], "general")
    assert code == 0, rec["checks"]
    assert set(rec["checks"]) == {"known_answer", "smoke", "unseen_model", "out_of_suite_qldpc", "out_of_suite_color"}
    assert set(rec["checks"]["known_answer"]["bases"]) == {"x", "z"}  # [[25,1,5]]
    assert set(rec["checks"]["known_answer"]["pooled"]) == {"color-memory", "qldpc-memory"}
    assert rec["checks"]["smoke"]["task"] == SUITE["smoke_task"]


def test_the_out_of_suite_model_is_undecomposed_and_in_no_task():
    tids = SUITE["out_of_suite_tasks"] + SUITE["out_of_suite_color_tasks"]
    assert {t["id"] for t in SUITE["tasks"] if t["role"] == "out_of_suite"} == set(tids)
    assert not {t.rsplit("-", 2)[0] for t in tids} & set(categories.tasks_of(evaluate.ranked_tasks()))
    for tid in tids:
        text = evaluate.model_text(tid)
        assert "^" not in text
        assert max(len([t for t in line.split() if t.startswith("D")]) for line in text.splitlines()) > 2


def test_the_fault_sample_is_fixed_and_split_by_group():
    _, obs = known_answer.single_fault_shots(stim.DetectorErrorModel(evaluate.model_text(QLDPC[0] + "-x-p0.004")))
    keep = known_answer.sample_faults(obs, 50, 1)
    assert np.array_equal(keep, known_answer.sample_faults(obs, 50, 1)) and len(set(keep)) == 100
    assert obs[keep].any(axis=1).sum() == 50
    assert len(known_answer.sample_faults(obs[:7], 50, 1)) == 7  # a small group is taken whole


def test_the_gate_never_allows_less_time_per_shot_than_the_task():
    shots = 2 * (2 * SUITE["known_answer_sample"] + 1)
    for task in evaluate.ranked_tasks():
        cap = evaluate.task_gate_cap(SUITE, task, shots)
        budget, nominal = categories.budget(SUITE, task)
        slowest = nominal * evaluate.CAP_CEILING / (2 * budget)
        assert cap >= evaluate.GATE_CAP_S and cap >= shots * slowest
    assert evaluate.task_gate_cap({**SUITE, "shots_per_basis": {}}, QLDPC[0], shots) == evaluate.GATE_CAP_S


def test_every_workflow_that_runs_the_checks_passes_the_declared_tasks():
    calls = []
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        text = wf.read_text().replace("\\\n", " ")
        calls += [(wf.name, line) for line in text.splitlines() if "evaluate.py checks" in line]
    assert {name for name, _ in calls} >= {"official.yml", "preflight.yml", "tests.yml"}
    assert not [c for c in calls if " --tasks " not in c[1]]

"""Write each pinned baseline as an ordinary submission, so it goes through the full path.

    python freeze/make_baselines.py --revision COMMIT [--authors @a @b]
    python freeze/make_baselines.py --revision COMMIT --setting SETTING --tasks TASK [TASK ...]
    python freeze/make_baselines.py --revision COMMIT --only NAME --tasks TASK [TASK ...]

Each baseline in suite.json becomes submissions/baseline-<name>/ with a
self-contained decoder.py (baselines/baselines.py with its settings as pinned
in suite.json, and no sweep variants) and a submission.json marked
`"baseline": true`. It then goes through the same pull request, preflight,
official run and board as any other entry. This form was run once, at the
freeze of v0.1, and is refused from suite version 0.2: submissions are immutable.

The second form writes one Relay-BP or VibeLSD setting that suite.json does not pin, for the
ranked tasks it names, as submissions/baseline-<setting>/ (issue #241). SETTING is a
Relay-BP decoder of baselines.py, such as relay_nconv5, or a name of the tuning grid,
such as relay_n1_g035_sf (sweep.tune_name), or a VibeLSD one, such as vibelsd_l32_m1, whose
module goes into the same file. --relay is the option's older name. It chooses nothing: which setting holds
which record is decided from the measurements.

The third form enters a baseline of suite.json on the ranked tasks it names, from suite
version 0.2 on, under an id with the version: submissions/baseline-<name>-v02/ (issue #218).

Standard library only, baselines.py read as text: evaluator/official.py's prepare job
calls decoder_source without the pinned environment.
"""

import argparse
import hashlib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evaluator"))
import categories  # noqa: E402

RELAY_NAME = re.compile(r"relay_n([1-9]\d*)_g(\d{3})_(bb|sf)(?:_l([1-9]\d*))?(?:_i([1-9]\d*))?")
VIBELSD_NAME = re.compile(r"vibelsd_l([1-9]\d*)_m([1-9]\d*)")
VIBELSD_IMPORT = "        from vibelsd import VibeLSD  # here, so that the pinned baselines never load numba\n"


def setting_call(attr):
    """The call that builds the setting `attr`. Relay-BP: its line in baselines.py, or what its tuning name says
    (sweep.tune_name). VibeLSD: what its name says, vibelsd_l<members>_m<solutions>."""
    m = VIBELSD_NAME.fullmatch(attr)
    if m:
        return f"vibelsd_with(size={m[1]}, stop={m[2]})"
    line = re.search(rf"^{re.escape(attr)} = (relay\(.*\))$", (ROOT / "baselines" / "baselines.py").read_text(), re.M)
    if line:
        return line[1]
    m = RELAY_NAME.fullmatch(attr)
    if not m:
        raise SystemExit(f"{attr}: neither a Relay-BP decoder of baselines/baselines.py nor a tuning name such as "
                         "relay_n1_g035_sf or vibelsd_l32_m1")
    nconv, gamma0, interval, legs, iters = m.groups()
    source = {"bb": "RELAY", "sf": "RELAY_SURFACE"}[interval]  # as baselines.RELAY_INTERVALS
    return (f"relay(stop_nconv={nconv}, gamma0={int(gamma0) / 100}, "
            f"gamma_dist_interval={source}[\"gamma_dist_interval\"]"
            + (f", num_sets={legs}" if legs else "") + (f", set_max_iter={iters}" if iters else "") + ")")


def decoder_source(attr, max_iter):
    src = (ROOT / "baselines" / "baselines.py").read_text()
    src = src.split("\n# Variants for the freeze measurements")[0].rstrip() + "\n"
    src, n = re.subn(r"max_iter=\d+, schedule=\"serial\"\)", f"max_iter={max_iter}, schedule=\"serial\")", src)
    if n != 1:
        raise SystemExit("could not pin max_iter in baselines.py")
    if not re.search(rf"^{re.escape(attr)} = ", src, re.M):  # a setting defined after the cut, in a loop, or nowhere
        call = setting_call(attr)
        if call.startswith("vibelsd_with("):  # an entry is one file, so vibelsd.py goes into it
            if src.count(VIBELSD_IMPORT) != 1:
                raise SystemExit("could not find where baselines.py imports vibelsd.py")
            src = src.replace(VIBELSD_IMPORT, "")
            src += "\n\n" + (ROOT / "baselines" / "vibelsd.py").read_text().rstrip() + "\n"
        src += f"\n\n{attr} = {call}\n"
    return src + f"\n# The entry point named in submission.json.\ndecoder = {attr}\n"


def write_entry(name, attr, tasks, track, description, suite, args):
    version = suite["version"].split("-")[0]
    d = ROOT / "submissions" / f"baseline-{name}"
    d.mkdir(parents=True, exist_ok=True)
    src = decoder_source(attr, suite["max_iter"])
    (d / "decoder.py").write_text(src)
    sub = {
        "schema_version": "0.1",
        "challenge_id": "qec.decoder",
        "challenge_version": version,
        "track_id": track,
        "task_ids": [f"{t}@{version}" for t in tasks],
        "submission_id": f"baseline-{name}",
        "authors": args.authors,
        "baseline": True,
        "decoder": "decoder:decoder",
        "training_regime": "general",
        "description": f"Pinned baseline: {description}.",
        "artifact": {"kind": "python-module", "path": "decoder.py",
                     "sha256": hashlib.sha256(src.encode()).hexdigest()},
        "provenance": {"source_repository": "https://github.com/unitaryfoundation/decoder-challenge",
                       "source_revision": args.revision},
    }
    (d / "submission.json").write_text(json.dumps(sub, indent=1) + "\n")
    print(d.relative_to(ROOT), len(tasks), "tasks")


def settings_of(name, b, max_iter):
    return b["settings"] + ("" if "matching" in name or name == "relaybp" else f", max_iter {max_iter}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--revision", required=True, help="the commit whose baselines.py this copies")
    ap.add_argument("--authors", nargs="+", default=["@MathysRennela", "@vprusso"])
    which = ap.add_mutually_exclusive_group()
    which.add_argument("--only", nargs="+", help="write only these baseline names from suite.json; one, with --tasks")
    which.add_argument("--relay", "--setting", dest="relay", metavar="SETTING",
                       help="write this Relay-BP or VibeLSD setting instead, for --tasks")
    ap.add_argument("--tasks", nargs="+", help="with --relay or --only: the ranked names it enters, <track>.<code>[.1x]")
    args = ap.parse_args(argv)
    if args.relay and not args.tasks or args.tasks and not (args.relay or len(args.only or []) == 1):
        ap.error("--tasks goes with --relay, or with --only and one name")
    suite = json.loads((ROOT / "suite" / "suite.json").read_text())
    max_iter = suite["max_iter"]
    if not isinstance(max_iter, int):
        raise SystemExit("suite.json has no pinned max_iter yet")
    later = categories.in_force(suite["version"])
    if later and not args.tasks:
        raise SystemExit(f"suite {suite['version']}: the entries of v0.1 never change, so name one baseline and its tasks")
    unknown = sorted(set(args.only or []) - set(suite["baselines"]))
    if unknown:
        raise SystemExit(f"unknown baseline(s): {unknown}")
    if args.tasks:
        unknown = sorted(set(args.tasks) - set(categories.ranked(suite)))
        if unknown:
            raise SystemExit(f"not ranked in suite {suite['version']}: {unknown}")
        tasks = list(dict.fromkeys(args.tasks))
        if args.relay:
            name, attr = args.relay.replace("_", "-"), args.relay
        else:
            b = suite["baselines"][args.only[0]]
            off = [t for t in tasks if t.split(".", 1)[0] not in b["tracks"]]
            if off or not later:
                raise SystemExit(f"{args.only[0]} is not a baseline of {off}" if off else
                                 "--only with --tasks starts with suite version 0.2")
            name, attr = f"{args.only[0]}-v{''.join(suite['version'].split('.')[:2])}", b["module"].split(":", 1)[1]
        if (ROOT / "submissions" / f"baseline-{name}").exists():
            raise SystemExit(f"submissions/baseline-{name}/ exists already, and a merged entry never changes")
        tracks = {t.split(".", 1)[0] for t in tasks}
        write_entry(name, attr, tasks, tracks.pop() if len(tracks) == 1 else "all",
                    f"{'VibeLSD' if VIBELSD_NAME.fullmatch(attr) else 'Relay-BP'}, {attr} = {setting_call(attr)}" if args.relay else settings_of(args.only[0], b, max_iter),
                    suite, args)
        return
    selected = suite["baselines"]
    if args.only:
        selected = {k: selected[k] for k in args.only}
    for name, b in selected.items():
        tasks = []
        for t in suite["tasks"]:
            task = t["id"].rsplit("-", 2)[0]
            if t["role"] in ("scored", "reference") and t["track"] in b["tracks"] and task not in tasks:
                tasks.append(task)
        write_entry(name, b["module"].split(":", 1)[1], tasks, b["tracks"][0] if len(b["tracks"]) == 1 else "all",
                    settings_of(name, b, max_iter), suite, args)


if __name__ == "__main__":
    main()

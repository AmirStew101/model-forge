"""Measure every animation clip of a character GLB and report faults with numbers.

Part of Model Forge.

    python check_anims.py <glb> --config <character>.json [--events events.json]
                          [--clips a,b] [--json out.json] [--compare older.glb [--older-events f]]

Needs numpy. Exit code 0 when every clip passes, 1 when a clip has a fault, 2 when it cannot run.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

# Python's isolated mode (-I) leaves the script's own folder off the path.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import checks
from character import Character, allows
from defaults import with_defaults


class Result:
    """What one clip's checks found, small enough to pass between processes."""

    def __init__(self, clip):
        """Keep the clip's faults and numbers, not its samples."""
        self.name, self.kind, self.end = clip.name, clip.kind, clip.end
        self.faults, self.numbers, self.notes, self.remarks = clip.faults, clip.numbers, clip.notes, clip.remarks

    def open_faults(self):
        """The faults nobody has accepted."""
        return [fault for fault in self.faults if "allowed" not in fault]


WORKER = {}


def load_worker(glb, config, events):
    """Load the character once in each worker process."""
    WORKER["character"] = Character(glb, config, events)


def run_in_worker(name):
    """Check one clip in a worker process."""
    return Result(checks.run(WORKER["character"], name))


def check(character, names, jobs):
    """Run the checks on each named clip, on several processes when asked, longest clips first."""
    jobs = min(jobs, len(names))
    if jobs <= 1:
        return {name: Result(checks.run(character, name)) for name in names}
    longest = sorted(names, key=character.length, reverse=True)
    spec = (str(character.path), character.config, str(character.events_path) if character.events_path else None)
    with ProcessPoolExecutor(jobs, initializer=load_worker, initargs=spec) as pool:
        done = dict(zip(longest, pool.map(run_in_worker, longest)))
    return {name: done[name] for name in names}


def line(clip, shown=2):
    """One clip's result: PASS, or its faults worst first with at most a few of each check.

    Faults on the allow list are shown after the others with their reason, and do not fail the clip.
    """
    faults = clip.open_faults()
    remarks = "".join(" (note: %s)" % remark for remark in clip.remarks)
    accepted = "".join(" (allowed: [%s] %s -- %s)" % (fault["check"], fault["text"], fault["allowed"])
                       for fault in clip.faults if "allowed" in fault)
    if not faults:
        return "PASS %s%s%s" % (clip.name, accepted, remarks)
    totals, taken, parts = {}, {}, []
    for fault in faults:
        totals[fault["check"]] = totals.get(fault["check"], 0) + 1
    for fault in faults:
        kind = fault["check"]
        taken[kind] = taken.get(kind, 0) + 1
        if taken[kind] > shown:
            continue
        more = totals[kind] - shown if taken[kind] == shown else 0
        parts.append("[%s] %s%s" % (kind, fault["text"], " (+%d more)" % more if more > 0 else ""))
    return "FAIL %s: %s%s%s" % (clip.name, "; ".join(parts), accepted, remarks)


def summary(results, seconds):
    """Counts of clips and faults, by check."""
    failed = [clip for clip in results.values() if clip.open_faults()]
    by_check = {}
    for clip in failed:
        for kind in {fault["check"] for fault in clip.open_faults()}:
            by_check[kind] = by_check.get(kind, 0) + 1
    listed = ", ".join("%s %d" % item for item in sorted(by_check.items(), key=lambda item: -item[1]))
    accepted = sum("allowed" in fault for clip in results.values() for fault in clip.faults)
    return "%d clips: %d pass, %d fail in %.1f s%s%s" % (
        len(results), len(results) - len(failed), len(failed), seconds,
        ". Clips failing each check: " + listed if listed else "",
        ". Faults on the allow list: %d" % accepted if accepted else "")


def record(clip):
    """Everything measured on a clip, for the JSON file."""
    return {"passed": not clip.open_faults(), "kind": clip.kind, "last_frame": round(clip.end, 3),
            "faults": clip.faults, "numbers": clip.numbers, "notes": clip.notes, "remarks": clip.remarks}


def unused_allow_entries(config, results):
    """Allow entries for checked clips that no longer cover any fault: remove or update them."""
    return [entry for entry in config.get("allow", []) if entry["clip"] in results and not any(
        allows(entry, fault) for fault in results[entry["clip"]].faults)]


def changed_clips(older, newer, tolerance=1e-4):
    """{clip: why it differs} between the animations of two files."""
    out = {}
    first, second = older.glb.animations, newer.glb.animations
    for name in sorted(set(first) | set(second)):
        if name not in first or name not in second:
            out[name] = "only in the %s file" % ("newer" if name in second else "older")
            continue
        a = {(older.glb.names[node], path): track for (node, path), track in first[name].items()}
        b = {(newer.glb.names[node], path): track for (node, path), track in second[name].items()}
        differing = [key for key in set(a) | set(b) if key not in a or key not in b or differs(a[key], b[key], tolerance)]
        events = older.info(name).get("events") != newer.info(name).get("events")
        if differing or events:
            words = "%d tracks differ" % len(differing) if differing else "same tracks"
            out[name] = words + (", events differ" if events else "")
    return out


def differs(a, b, tolerance):
    """Whether two keyed tracks differ; a quaternion and its negative are the same turn."""
    if a[0].shape != b[0].shape or a[1].shape != b[1].shape:
        return True
    if np.abs(a[0] - b[0]).max() > tolerance:
        return True
    gap = np.abs(a[1] - b[1]).max(axis=1)
    if a[1].shape[1] == 4:
        gap = np.minimum(gap, np.abs(a[1] + b[1]).max(axis=1))
    return gap.max() > tolerance


def arguments():
    """The command line."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("glb")
    parser.add_argument("--config", required=True)
    parser.add_argument("--events", help="default: events.json beside the GLB")
    parser.add_argument("--clips", help="comma separated clip names; default all")
    parser.add_argument("--json", dest="out", help="write every measured number here")
    parser.add_argument("--compare", help="an older GLB: check only the clips that changed, before and after")
    parser.add_argument("--older-events", help="default: events.json beside the older GLB, else the newer one")
    parser.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 1) // 3)),
                        help="clips checked at once (default %(default)s)")
    return parser.parse_args()


def names_to_check(character, wanted):
    """The clips named on the command line, or all of them."""
    if not wanted:
        return list(character.glb.animations)
    names = [name.strip() for name in wanted.split(",") if name.strip()]
    unknown = [name for name in names if name not in character.glb.animations]
    if unknown:
        raise ValueError("no clip named %s in %s" % (", ".join(unknown), character.path))
    return names


def compare(args, config, character):
    """Check only what changed since an older file and print each changed clip before and after."""
    started = time.time()
    events = args.older_events
    if not events:
        beside = Path(args.compare).with_name("events.json")
        events = beside if beside.is_file() else character.events_path
    older = Character(args.compare, config, events)
    print("older: %s (events %s)\nnewer: %s (events %s)" % (
        older.path, older.events_path, character.path, character.events_path))
    changed = changed_clips(older, character)
    if args.clips:
        changed = {name: why for name, why in changed.items() if name in args.clips.split(",")}
    print("%d of %d clips changed" % (len(changed), len(set(older.glb.animations) | set(character.glb.animations))))
    before = check(older, [name for name in changed if name in older.glb.animations], args.jobs)
    after = check(character, [name for name in changed if name in character.glb.animations], args.jobs)
    for name, why in changed.items():
        print("\n%s (%s)" % (name, why))
        for label, results in (("before", before), ("after ", after)):
            if name in results:
                print("  %s %d faults: %s" % (label, len(results[name].open_faults()), line(results[name])))
    seconds = time.time() - started
    print("\nbefore: " + summary(before, seconds))
    print("after:  " + summary(after, seconds))
    report = {"older": str(older.path), "newer": str(character.path), "changed": changed,
              "before": {name: record(clip) for name, clip in before.items()},
              "after": {name: record(clip) for name, clip in after.items()}}
    return report, any(clip.open_faults() for clip in after.values())


def main():
    """Load, check, print one line per clip and a summary."""
    sys.stdout.reconfigure(encoding="utf-8")
    args = arguments()
    started = time.time()
    try:
        config = with_defaults(json.loads(Path(args.config).read_text(encoding="utf-8-sig")))
        character = Character(args.glb, config, args.events)
        if not character.events_path:
            print("no events file: joins, weapons, tell, kinds and events are not checked, and no jump windows are known")
        if args.compare:
            report, failed = compare(args, config, character)
        else:
            results = check(character, names_to_check(character, args.clips), args.jobs)
            for clip in results.values():
                print(line(clip))
            seconds = time.time() - started
            total = summary(results, seconds)
            print(total)
            report = {"file": str(character.path), "events": str(character.events_path or ""),
                      "seconds": round(seconds, 2), "summary": total, "not_covered": config["not_covered"],
                      "clips": {name: record(clip) for name, clip in results.items()}}
            for entry in unused_allow_entries(config, results):
                print("allow entry matched nothing: %s %s %s" % (entry["clip"], entry["check"], entry.get("frames")))
            failed = any(clip.open_faults() for clip in results.values())
    except (OSError, ValueError, KeyError) as error:
        print("cannot check: %s: %s" % (type(error).__name__, error), file=sys.stderr)
        return 2
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

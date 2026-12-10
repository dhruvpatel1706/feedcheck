"""Command line: ``feedcheck experiment|sweep-checksum|counterexamples|episode|same-*``."""

from __future__ import annotations

import argparse
import hashlib
import json
import shlex
import sys
from dataclasses import asdict
from pathlib import Path

from feedcheck.experiment import (
    Plan,
    parse_names,
    parse_overrides,
    parse_seeds,
    run_plan,
    run_sweep,
    write_json,
)
from feedcheck.runner import RunConfig, run_episode
from feedcheck.strategies import STRATEGY_NAMES
from feedcheck.workload import SCENARIOS, generate

DETERMINISTIC_FILES = ("episodes.jsonl", "summary.json", "summary.md", "headline.md")


def _record_command(out: Path, argv: list[str]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "command.txt").write_text("feedcheck " + shlex.join(argv) + "\n")


def _same_files(args: argparse.Namespace) -> int:
    bad = 0
    for name in DETERMINISTIC_FILES:
        a = hashlib.sha256((Path(args.a) / name).read_bytes()).hexdigest()
        b = hashlib.sha256((Path(args.b) / name).read_bytes()).hexdigest()
        print(f"{'same' if a == b else 'DIFFERENT'}  {name}  {a}  {b}")
        bad += a != b
    return 1 if bad else 0


def _load(folder: str) -> dict[tuple[str, str, int], dict[str, object]]:
    out = {}
    for line in (Path(folder) / "episodes.jsonl").read_text().splitlines():
        rec = json.loads(line)
        rec.pop("extra", None)
        out[(rec["scenario"], rec["strategy"], rec["seed"])] = rec
    return out


def _same_metrics(args: argparse.Namespace) -> int:
    a, b = _load(args.a), _load(args.b)
    shared = sorted(set(a) & set(b))
    different = [k for k in shared if a[k] != b[k]]
    print(
        f"compared {len(shared)} episodes present in both runs "
        f"(every field except sink-specific extras): "
        f"{len(shared) - len(different)} identical, {len(different)} different"
    )
    for k in different:
        print("  different:", *k)
    return 1 if different or not shared else 0


def _experiment(args: argparse.Namespace) -> int:
    plan = Plan(
        scenarios=parse_names(args.scenarios, SCENARIOS),
        strategies=parse_names(args.strategies, STRATEGY_NAMES),
        seeds=parse_seeds(args.seeds),
        sink=args.sink,
        cfg=RunConfig(),
        overrides=parse_overrides(args.set),
    )
    workdir = Path(args.workdir) if args.workdir else None
    if workdir:
        workdir.mkdir(parents=True, exist_ok=True)
    _record_command(Path(args.out), args.argv)
    run_plan(plan, Path(args.out), workdir=workdir)
    print((Path(args.out) / "headline.md").read_text())
    return 0


def _sweep(args: argparse.Namespace) -> int:
    _record_command(Path(args.out), args.argv)
    run_sweep(args.scenario, parse_seeds(args.seeds), Path(args.out))
    print((Path(args.out) / "sweep.md").read_text())
    return 0


def _counterexamples(args: argparse.Namespace) -> int:
    from feedcheck.counterexamples import FAMILIES, search  # needs hypothesis (dev group)

    out = Path(args.out)
    _record_command(out, args.argv)
    records = []
    for family in FAMILIES:
        record = search(family, max_examples=args.max_examples)
        records.append(record)
        print(
            f"{family.name}: {'found' if record['found'] else 'none found'} "
            f"({family.strategy}, up to {args.max_examples} examples)"
        )
    write_json(out / "counterexamples.json", records)
    return 0


def _episode(args: argparse.Namespace) -> int:
    schedule = generate(SCENARIOS[args.scenario], args.seed)
    result = run_episode(schedule, args.strategy, RunConfig(), sink=args.sink)
    record = asdict(result)
    record.pop("lag_hist")
    record.pop("lag_hist_by_kind")
    print(json.dumps(record, indent=1, sort_keys=True))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="feedcheck", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("experiment", help="run scenarios x strategies x seeds")
    p.add_argument("--scenarios", default="all")
    p.add_argument("--strategies", default="all")
    p.add_argument("--seeds", default="0-4")
    p.add_argument("--sink", choices=("memory", "delta"), default="delta")
    p.add_argument("--out", required=True)
    p.add_argument("--workdir", default=None, help="where Delta tables live during a run")
    p.add_argument(
        "--set",
        action="append",
        metavar="FIELD=VALUE",
        help="override a scenario field for every scenario, e.g. --set hot_share=0",
    )
    p.set_defaults(func=_experiment)

    p = sub.add_parser("sweep-checksum", help="checksum compare cost against bucket shape")
    p.add_argument("--scenario", default="all_faults", choices=sorted(SCENARIOS))
    p.add_argument("--seeds", default="0-2")
    p.add_argument("--out", required=True)
    p.set_defaults(func=_sweep)

    p = sub.add_parser("counterexamples", help="search minimal failing schedules")
    p.add_argument("--max-examples", type=int, default=2000)
    p.add_argument("--out", required=True)
    p.set_defaults(func=_counterexamples)

    p = sub.add_parser("episode", help="run one episode and print its metrics")
    p.add_argument("--scenario", default="all_faults", choices=sorted(SCENARIOS))
    p.add_argument("--strategy", default="cdc", choices=STRATEGY_NAMES)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--sink", choices=("memory", "delta"), default="memory")
    p.set_defaults(func=_episode)

    p = sub.add_parser("same-files", help="compare the deterministic outputs of two runs")
    p.add_argument("a")
    p.add_argument("b")
    p.set_defaults(func=_same_files)

    p = sub.add_parser("same-metrics", help="compare per-episode metrics of two runs")
    p.add_argument("a")
    p.add_argument("b")
    p.set_defaults(func=_same_metrics)

    argv = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(argv)
    args.argv = argv
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())

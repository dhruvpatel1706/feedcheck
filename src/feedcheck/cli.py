"""Command line: ``feedcheck experiment|sweep-checksum|counterexamples|episode``."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from feedcheck.experiment import (
    Plan,
    parse_names,
    parse_seeds,
    run_plan,
    run_sweep,
    write_json,
)
from feedcheck.runner import RunConfig, run_episode
from feedcheck.strategies import STRATEGY_NAMES
from feedcheck.workload import SCENARIOS, generate


def _experiment(args: argparse.Namespace) -> int:
    plan = Plan(
        scenarios=parse_names(args.scenarios, SCENARIOS),
        strategies=parse_names(args.strategies, STRATEGY_NAMES),
        seeds=parse_seeds(args.seeds),
        sink=args.sink,
        cfg=RunConfig(),
    )
    workdir = Path(args.workdir) if args.workdir else None
    if workdir:
        workdir.mkdir(parents=True, exist_ok=True)
    run_plan(plan, Path(args.out), workdir=workdir)
    print((Path(args.out) / "headline.md").read_text())
    return 0


def _sweep(args: argparse.Namespace) -> int:
    run_sweep(args.scenario, parse_seeds(args.seeds), Path(args.out))
    print((Path(args.out) / "sweep.md").read_text())
    return 0


def _counterexamples(args: argparse.Namespace) -> int:
    from feedcheck.counterexamples import FAMILIES, search  # needs hypothesis (dev group)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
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

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())

"""Run a matrix of (scenario x strategy x seed) episodes, then summarise and render it.

Deterministic outputs (``episodes.jsonl``, ``summary.json``, ``summary.md``, ``headline.md``)
depend only on the plan. Wall-clock timings and the machine description go to separate files
(``timing.json``, ``environment.json``) so two runs can be compared byte for byte.
"""

from __future__ import annotations

import json
import platform
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from feedcheck.metrics import KINDS, EpisodeResult, percentile
from feedcheck.model import Schedule
from feedcheck.runner import RunConfig, run_episode
from feedcheck.strategies import STRATEGY_NAMES, StrategyConfig
from feedcheck.workload import SCENARIOS, Scenario, generate

ALARM_FOR = {
    "outage": "source_unavailable",
    "frozen_export": "frozen_export",
    "login_refused": "login_refused",
    "schema_drift": "schema_drift",
}

LABELS = {
    "watermark_gt": "Watermark `>`",
    "watermark_ge": "Watermark `>=`",
    "watermark_lookback": "Watermark `>=`, 2 min lookback",
    "watermark_full_compare": "Watermark `>=` + hourly full compare",
    "watermark_checksum": "Watermark `>=` + hourly checksum bisection",
    "cdc": "Log-based CDC (seq-guarded merge)",
    "cdc_unguarded": "Log-based CDC, no seq guard (ablation)",
}


@dataclass(frozen=True)
class Plan:
    scenarios: tuple[str, ...]
    strategies: tuple[str, ...]
    seeds: tuple[int, ...]
    sink: str = "memory"
    cfg: RunConfig = field(default_factory=RunConfig)
    overrides: tuple[tuple[str, str], ...] = ()  # scenario fields, e.g. (("hot_share", "0"),)

    def scenario(self, name: str) -> Scenario:
        sc = SCENARIOS[name]
        types = {f.name: type(getattr(sc, f.name)) for f in fields(sc)}
        changes: dict[str, Any] = {}
        for key, value in self.overrides:
            if key not in types or key == "name":
                raise SystemExit(f"unknown scenario field {key!r}; known: {sorted(types)}")
            changes[key] = types[key](value)
        return replace(sc, **changes)


def parse_overrides(items: list[str] | None) -> tuple[tuple[str, str], ...]:
    out = []
    for item in items or []:
        key, sep, value = item.partition("=")
        if not sep:
            raise SystemExit(f"--set expects field=value, got {item!r}")
        out.append((key.strip(), value.strip()))
    return tuple(out)


def parse_seeds(text: str) -> tuple[int, ...]:
    """'0-4' -> (0, 1, 2, 3, 4); '1,3' -> (1, 3)."""
    out: list[int] = []
    for part in text.split(","):
        if "-" in part:
            lo, hi = part.split("-")
            out.extend(range(int(lo), int(hi) + 1))
        elif part:
            out.append(int(part))
    return tuple(out)


def parse_names(text: str, known: Iterable[str]) -> tuple[str, ...]:
    known = tuple(known)
    if text == "all":
        return known
    names = tuple(n for n in text.split(",") if n)
    unknown = [n for n in names if n not in known]
    if unknown:
        raise SystemExit(f"unknown names {unknown}; known: {', '.join(known)}")
    return names


def detection(schedule: Schedule, result: EpisodeResult, cfg: RunConfig) -> dict[str, Any]:
    """Match alarms to fault windows: delay to first matching alarm, and false alarms."""
    windows = []
    matched: set[int] = set()
    for w in schedule.faults:
        want = ALARM_FOR.get(str(w.kind))
        delay = None
        if want is not None:
            for i, (tick, kind) in enumerate(result.alarms):
                if kind == want and w.start <= tick <= w.end + cfg.poll_interval:
                    matched.add(i)
                    delay = tick - w.start if delay is None else min(delay, tick - w.start)
        windows.append({"kind": str(w.kind), "start": w.start, "end": w.end, "delay": delay})
    false = [list(a) for i, a in enumerate(result.alarms) if i not in matched]
    return {"windows": windows, "false_alarms": false}


def run_plan(
    plan: Plan,
    out: Path,
    *,
    workdir: Path | None = None,
    log: Callable[[str], None] = print,
) -> list[dict[str, Any]]:
    out.mkdir(parents=True, exist_ok=True)
    episodes: list[dict[str, Any]] = []
    timing: list[dict[str, Any]] = []
    started = time.perf_counter()
    total = len(plan.scenarios) * len(plan.seeds) * len(plan.strategies)
    done = 0
    for scen in plan.scenarios:
        for seed in plan.seeds:
            schedule = generate(plan.scenario(scen), seed, plan.cfg.poll_interval)
            for strat in plan.strategies:
                t0 = time.perf_counter()
                result = run_episode(schedule, strat, plan.cfg, sink=plan.sink, workdir=workdir)
                seconds = time.perf_counter() - t0
                record = asdict(result)
                record["detection"] = detection(schedule, result, plan.cfg)
                episodes.append(record)
                timing.append(
                    {
                        "scenario": scen,
                        "strategy": strat,
                        "seed": seed,
                        "sink": plan.sink,
                        "seconds": round(seconds, 4),
                    }
                )
                done += 1
                log(
                    f"[{done}/{total}] {scen} {strat} seed={seed} sink={plan.sink} "
                    f"wrong={result.final_mismatched_rows} {seconds:.2f}s"
                )
    elapsed = time.perf_counter() - started
    summary = summarize(episodes)
    meta = plan_meta(plan)
    write_json_lines(out / "episodes.jsonl", episodes)
    write_json(out / "summary.json", {"plan": meta, "rows": summary})
    (out / "summary.md").write_text(render_summary(meta, summary))
    (out / "headline.md").write_text(render_headline(meta, summary))
    secs = [t["seconds"] for t in timing]
    write_json(
        out / "timing.json",
        {
            "episodes": timing,
            "total_seconds": round(elapsed, 2),
            "per_episode_median_seconds": round(sorted(secs)[len(secs) // 2], 4) if secs else None,
            "per_episode_max_seconds": round(max(secs), 4) if secs else None,
        },
    )
    write_json(out / "environment.json", environment())
    return episodes


def plan_meta(plan: Plan) -> dict[str, Any]:
    return {
        "scenarios": {s: asdict(plan.scenario(s)) for s in plan.scenarios},
        "strategies": list(plan.strategies),
        "seeds": list(plan.seeds),
        "sink": plan.sink,
        "config": asdict(plan.cfg),
    }


def environment() -> dict[str, Any]:
    env: dict[str, Any] = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "sqlite": sqlite3.sqlite_version,
    }
    try:
        import deltalake
        import pyarrow

        env["deltalake"] = deltalake.__version__
        env["pyarrow"] = pyarrow.__version__
    except ImportError:  # pragma: no cover - both are declared dependencies
        pass
    return env


def write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n")


def write_json_lines(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


def _merge(hists: Iterable[dict[Any, int]]) -> dict[int, int]:
    total: Counter[int] = Counter()
    for h in hists:
        for k, v in h.items():
            total[int(k)] += v
    return dict(total)


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def _mean(values: list[int]) -> float:
    return round(sum(values) / len(values), 1) if values else 0.0


def summarize(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in episodes:
        groups[(e["scenario"], e["strategy"])].append(e)
    scen_order = {s: i for i, s in enumerate(SCENARIOS)}
    strat_order = {s: i for i, s in enumerate(STRATEGY_NAMES)}
    rows = []
    for (scen, strat), es in sorted(
        groups.items(), key=lambda kv: (scen_order.get(kv[0][0], 99), strat_order.get(kv[0][1], 99))
    ):
        changes = {k: sum(e["changes"][k] for e in es) for k in KINDS}
        missed = {k: sum(e["missed"][k] for e in es) for k in KINDS}
        hist = _merge(e["lag_hist"] for e in es)
        by_kind = {}
        for kind in ("delete", "silent_update", "late", "boundary"):
            h = _merge(e["lag_hist_by_kind"].get(kind, {}) for e in es)
            by_kind[kind] = {
                "p50": percentile(h, 50),
                "p95": percentile(h, 95),
                "max": max(h) if h else None,
            }
        delays: dict[str, list[int]] = defaultdict(list)
        undetected: Counter[str] = Counter()
        for e in es:
            for w in e["detection"]["windows"]:
                if w["kind"] in ALARM_FOR:
                    if w["delay"] is None:
                        undetected[w["kind"]] += 1
                    else:
                        delays[w["kind"]].append(w["delay"])
        rows.append(
            {
                "scenario": scen,
                "strategy": strat,
                "episodes": len(es),
                "changes": changes,
                "missed": missed,
                "missed_pct": {k: _pct(missed[k], changes[k]) for k in KINDS},
                "wrong_rows_mean": _mean([e["final_mismatched_rows"] for e in es]),
                "wrong_rows_max": max(e["final_mismatched_rows"] for e in es),
                "consistent_episodes": sum(1 for e in es if e["final_mismatched_rows"] == 0),
                "duplicates_mean": _mean([e["duplicates"] for e in es]),
                "sink_writes_mean": _mean([e["sink_writes"] for e in es]),
                "rows_read_source_mean": _mean([e["rows_read_source"] for e in es]),
                "rows_transferred_mean": _mean([e["rows_transferred"] for e in es]),
                "hashes_transferred_mean": _mean([e["hashes_transferred"] for e in es]),
                "sink_rows_scanned_mean": _mean([e["sink_rows_scanned"] for e in es]),
                "compares_mean": _mean([e["compares"] for e in es]),
                "lag": {
                    "p50": percentile(hist, 50),
                    "p95": percentile(hist, 95),
                    "p99": percentile(hist, 99),
                    "max": max(hist) if hist else None,
                },
                "lag_by_kind": by_kind,
                "detect_delay": {
                    k: {"mean": _mean(v), "max": max(v), "n": len(v)}
                    for k, v in sorted(delays.items())
                },
                "undetected": dict(sorted(undetected.items())),
                "false_alarms": sum(len(e["detection"]["false_alarms"]) for e in es),
            }
        )
    return rows


def _fmt_pct(value: float | None) -> str:
    return "-" if value is None else f"{value:.1f}%"


def _fmt_num(value: float | int | None) -> str:
    if value is None:
        return "-"
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.1f}"
    return f"{int(value):,}"


def _row(r: dict[str, Any]) -> str:
    m = r["missed_pct"]
    lag = r["lag"]
    cells = [
        LABELS.get(r["strategy"], r["strategy"]),
        _fmt_pct(m["delete"]),
        _fmt_pct(m["silent_update"]),
        _fmt_pct(m["late"]),
        _fmt_pct(m["boundary"]),
        _fmt_num(r["wrong_rows_mean"]),
        _fmt_num(r["duplicates_mean"]),
        f"{_fmt_num(lag['p50'])} / {_fmt_num(lag['p95'])} / {_fmt_num(lag['max'])}",
        _fmt_num(r["rows_read_source_mean"]),
        _fmt_num(r["rows_transferred_mean"]),
        _fmt_num(r["hashes_transferred_mean"]),
        _fmt_num(r["sink_writes_mean"]),
    ]
    return "| " + " | ".join(cells) + " |"


TABLE_HEAD = (
    "| Strategy | Missed deletes | Missed silent updates | Missed late commits "
    "| Missed same-second commits | Wrong rows at end | Duplicate deliveries "
    "| Lag p50 / p95 / max (s) | Rows read at source | Rows transferred | Hashes transferred "
    "| Sink writes |\n"
    "|---|---|---|---|---|---|---|---|---|---|---|---|"
)


def render_table(rows: list[dict[str, Any]], scenario: str) -> str:
    body = [_row(r) for r in rows if r["scenario"] == scenario]
    return TABLE_HEAD + "\n" + "\n".join(body) + "\n"


def render_summary(meta: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    seeds = meta["seeds"]
    parts = [
        "# Results\n",
        f"Sink: `{meta['sink']}`. Seeds: {seeds[0]}-{seeds[-1]} ({len(seeds)} per cell). "
        "Every number is a mean per episode over the seeds, except the missed percentages "
        "(pooled counts) and lag percentiles (pooled over every delivered change). "
        "Rows read and transferred exclude the initial load, which is the same for every "
        "strategy. `-` means the scenario has no changes of that kind.\n",
    ]
    for scen in meta["scenarios"]:
        parts.append(f"\n## {scen}\n\n{render_table(rows, scen)}")
        kinds = []
        for r in rows:
            if r["scenario"] != scen:
                continue
            bk = r["lag_by_kind"]
            if any(bk[k]["p50"] is not None for k in bk):
                kinds.append(
                    "| "
                    + LABELS.get(r["strategy"], r["strategy"])
                    + " | "
                    + " | ".join(
                        f"{_fmt_num(bk[k]['p50'])} / {_fmt_num(bk[k]['p95'])}"
                        for k in ("delete", "silent_update", "late", "boundary")
                    )
                    + " |"
                )
        if kinds:
            parts.append(
                "\nLag by change kind, p50 / p95 seconds (delivered changes only):\n\n"
                "| Strategy | Deletes | Silent updates | Late commits | Same-second commits |\n"
                "|---|---|---|---|---|\n" + "\n".join(kinds) + "\n"
            )
        alarms = [
            r
            for r in rows
            if r["scenario"] == scen and (r["detect_delay"] or r["undetected"] or r["false_alarms"])
        ]
        if alarms:
            lines = []
            for r in alarms:
                dd = (
                    "; ".join(
                        f"{k}: mean {_fmt_num(v['mean'])} s, max {v['max']} s ({v['n']})"
                        for k, v in r["detect_delay"].items()
                    )
                    or "-"
                )
                und = ", ".join(f"{k} {v}" for k, v in r["undetected"].items()) or "0"
                lines.append(
                    f"| {LABELS.get(r['strategy'], r['strategy'])} | {dd} | {und} "
                    f"| {r['false_alarms']} |"
                )
            parts.append(
                "\nAlarms (detection delay from the start of the fault window):\n\n"
                "| Strategy | Detection delay | Windows not detected | False alarms |\n"
                "|---|---|---|---|\n" + "\n".join(lines) + "\n"
            )
    return "".join(parts)


def _get(rows: list[dict[str, Any]], scen: str, strat: str) -> dict[str, Any] | None:
    for r in rows:
        if r["scenario"] == scen and r["strategy"] == strat:
            return r
    return None


def render_headline(meta: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    scen = "all_faults"
    wm = _get(rows, scen, "watermark_gt")
    full = _get(rows, scen, "watermark_full_compare")
    chk = _get(rows, scen, "watermark_checksum")
    cdc = _get(rows, scen, "cdc")
    if not (wm and full and chk and cdc):
        return "Headline needs all_faults with watermark_gt, both compares and cdc.\n"
    sc = meta["scenarios"][scen]
    n = wm["episodes"]
    z = full["rows_read_source_mean"] / wm["rows_read_source_mean"]
    w = 100 * chk["rows_transferred_mean"] / full["rows_transferred_mean"]
    v = chk["rows_read_source_mean"] / full["rows_read_source_mean"]
    c = cdc["rows_read_source_mean"] / wm["rows_read_source_mean"]
    return (
        f"In the all-faults scenario ({n} seeds; {sc['initial_rows']:,} rows at the start; "
        f"{sc['duration'] // 3600} simulated hours per episode), watermark-only loading (`>`) "
        f"missed {wm['missed_pct']['delete']:.1f}% of hard deletes and "
        f"{wm['missed_pct']['silent_update']:.1f}% of silent updates, and ended with "
        f"{wm['wrong_rows_mean']:,.1f} wrong rows per episode. Adding an hourly full compare "
        f"ended with 0 wrong rows in {full['consistent_episodes']}/{n} episodes at "
        f"{z:.1f}x the rows read at the source. The checksum-bucket compare with bisection "
        f"ended with 0 wrong rows in {chk['consistent_episodes']}/{n} episodes while "
        f"transferring {w:.1f}% of the rows the full compare transferred, but it read "
        f"{v:.2f}x as many rows at the source: the source still reads every row. Log-based "
        f"CDC ended with 0 wrong rows in {cdc['consistent_episodes']}/{n} episodes, reading "
        f"{c:.2f}x the rows of watermark-only.\n"
    )


SWEEP = ((16, 2, 16), (32, 2, 16), (64, 4, 16), (256, 4, 16), (1024, 8, 16), (64, 4, 8))


def run_sweep(
    scenario: str, seeds: tuple[int, ...], out: Path, log: Callable[[str], None] = print
) -> dict[str, Any]:
    """Checksum compare cost against bucket shape, with the full compare as the baseline."""
    out.mkdir(parents=True, exist_ok=True)
    base_cfg = RunConfig()
    rows: list[dict[str, Any]] = []
    variants: list[tuple[str, str, RunConfig]] = [
        ("watermark_ge", "watermark `>=` only", base_cfg),
        ("watermark_full_compare", "full compare", base_cfg),
    ]
    for top, fan, leaf in SWEEP:
        cfg = replace(base_cfg, strategy=StrategyConfig(top_width=top, fanout=fan, leaf_width=leaf))
        variants.append(("watermark_checksum", f"checksum top={top} fanout={fan} leaf={leaf}", cfg))
    for strat, label, cfg in variants:
        totals: Counter[str] = Counter()
        for seed in seeds:
            res = run_episode(generate(SCENARIOS[scenario], seed, cfg.poll_interval), strat, cfg)
            totals["rows_read_source"] += res.rows_read_source
            totals["rows_transferred"] += res.rows_transferred
            totals["hashes_transferred"] += res.hashes_transferred
            totals["wrong_rows"] += res.final_mismatched_rows
            log(f"{label} seed={seed} read={res.rows_read_source} xfer={res.rows_transferred}")
        rows.append(
            {
                "variant": label,
                "strategy": strat,
                "config": asdict(cfg.strategy),
                **{k: round(v / len(seeds), 1) for k, v in sorted(totals.items())},
            }
        )
    full = next(r for r in rows if r["variant"] == "full compare")
    lines = [
        f"# Checksum compare: cost against bucket shape ({scenario}, seeds "
        f"{seeds[0]}-{seeds[-1]}, mean per episode)\n",
        "| Variant | Rows read at source | vs full compare | Rows transferred "
        "| vs full compare | Hashes transferred | Wrong rows at end |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['variant']} | {_fmt_num(r['rows_read_source'])} "
            f"| {r['rows_read_source'] / full['rows_read_source']:.2f}x "
            f"| {_fmt_num(r['rows_transferred'])} "
            f"| {100 * r['rows_transferred'] / full['rows_transferred']:.1f}% "
            f"| {_fmt_num(r['hashes_transferred'])} | {_fmt_num(r['wrong_rows'])} |"
        )
    result = {"scenario": scenario, "seeds": list(seeds), "rows": rows}
    write_json(out / "sweep.json", result)
    (out / "sweep.md").write_text("\n".join(lines) + "\n")
    return result

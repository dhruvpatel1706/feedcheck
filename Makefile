# One-command targets. Everything runs from the uv lockfile; nothing needs the network
# after `make sync`.
export PYTHONPATH := src
UV ?= uv
RUN := $(UV) run --frozen --quiet

QUICK_SEEDS ?= 0-4
FULL_SEEDS ?= 0-19

.PHONY: help sync test test-fast lint typecheck check quick crosscheck sweep \
        counterexamples determinism reproduce experiment verify-quick clean \
        ablation-uniform-keys

help:
	@echo "make check        lint, types and the full test suite"
	@echo "make reproduce    every table in the README (about 8 minutes on an M-series laptop)"
	@echo "make experiment   the full matrix on the Delta sink, seeds $(FULL_SEEDS) (long: see README)"

sync:
	$(UV) sync --frozen

test:
	$(RUN) pytest -q

test-fast:
	$(RUN) pytest -q -m "not delta"

lint:
	$(RUN) ruff check src tests
	$(RUN) ruff format --check src tests

typecheck:
	$(RUN) mypy

check: lint typecheck test

# 9 scenarios x 7 strategies x 5 seeds on the reference sink (the in-memory merge model).
quick:
	@mkdir -p results/quick
	$(RUN) feedcheck experiment --sink memory --seeds $(QUICK_SEEDS) --out results/quick \
		2>&1 | tee results/quick/run.log

# Seed 0 of the same matrix on the Delta Lake sink; every batch is checked against the
# model, then the metrics are compared with the quick run.
crosscheck:
	@mkdir -p results/crosscheck
	$(RUN) feedcheck experiment --sink delta --seeds 0 --out results/crosscheck \
		2>&1 | tee results/crosscheck/run.log
	$(RUN) feedcheck same-metrics results/quick results/crosscheck \
		| tee results/crosscheck/same_metrics.txt

sweep:
	@mkdir -p results/sweep_checksum
	$(RUN) feedcheck sweep-checksum --scenario all_faults --seeds 0-2 \
		--out results/sweep_checksum 2>&1 | tee results/sweep_checksum/run.log

counterexamples:
	@mkdir -p results/counterexamples
	$(RUN) feedcheck counterexamples --max-examples 2000 --out results/counterexamples \
		2>&1 | tee results/counterexamples/run.log

# Run the quick matrix again in a scratch folder and compare the deterministic files.
determinism:
	@mkdir -p results/_scratch
	$(RUN) feedcheck experiment --sink memory --seeds $(QUICK_SEEDS) \
		--out results/_scratch/quick_again > /dev/null
	$(RUN) feedcheck same-files results/quick results/_scratch/quick_again \
		| tee results/determinism.txt

reproduce: quick crosscheck sweep counterexamples determinism ablation-uniform-keys

# Tonight: every cell on the Delta sink with 20 seeds.
experiment:
	@mkdir -p results/full
	$(RUN) feedcheck experiment --sink delta --seeds $(FULL_SEEDS) --out results/full \
		2>&1 | tee results/full/run.log

# CI: rerun the quick matrix and require byte-identical summaries to the committed ones.
verify-quick: determinism

clean:
	rm -rf results/_scratch .pytest_cache .mypy_cache .ruff_cache .hypothesis

# Workload ablation: the out-of-order scenario with uniformly random keys (no hot rows).
ablation-uniform-keys:
	@mkdir -p results/ablation_uniform_keys
	$(RUN) feedcheck experiment --sink memory --seeds $(QUICK_SEEDS) --scenarios out_of_order \
		--strategies cdc,cdc_unguarded --set hot_share=0 --out results/ablation_uniform_keys \
		2>&1 | tee results/ablation_uniform_keys/run.log

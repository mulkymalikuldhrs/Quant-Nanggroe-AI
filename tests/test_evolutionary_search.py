"""Evolutionary search core: determinism, full trial record, fail-closed fitness."""

from __future__ import annotations

import math

import pytest

from quant_nanggroe.research.evolutionary_search import (
    BudgetExceeded,
    EvaluationError,
    EvolutionConfig,
    evolve,
)


def quadratic(genome):
    return -sum((g - 0.25) ** 2 for g in genome)


def config(**overrides):
    base = dict(
        genome_length=4,
        population_size=12,
        generations=6,
        mutation_rate=0.4,
        mutation_scale=0.3,
        crossover_rate=0.5,
        elite_count=2,
        seed=7,
        max_evaluations=1000,
        bounds=(-1.0, 1.0),
    )
    base.update(overrides)
    return EvolutionConfig(**base)


def test_same_seed_reproduces_identical_search():
    first = evolve(config(), quadratic)
    second = evolve(config(), quadratic)
    assert first.best_genome == second.best_genome
    assert first.best_fitness == second.best_fitness
    assert [t.genome for t in first.trials] == [t.genome for t in second.trials]


def test_all_trials_are_recorded_not_only_the_winner():
    result = evolve(config(), quadratic)
    assert len(result.trials) == result.evaluations
    assert len({t.genome for t in result.trials}) >= 2
    assert result.ranked(3)[0].fitness == result.best_fitness


def test_search_improves_on_random_baseline():
    result = evolve(config(generations=25), quadratic)
    initial = [t.fitness for t in result.trials if t.generation == 0]
    baseline = sum(initial) / len(initial)
    assert result.best_fitness > baseline


def test_non_finite_fitness_is_refused():
    with pytest.raises(EvaluationError):
        evolve(config(), lambda genome: math.nan)


def test_non_numeric_fitness_is_refused():
    with pytest.raises(EvaluationError):
        evolve(config(), lambda genome: "high")


def test_raising_oracle_fails_closed():
    def boom(genome):
        raise RuntimeError("sandbox failure")

    with pytest.raises(RuntimeError):
        evolve(config(), boom)


def test_budget_is_enforced():
    with pytest.raises(BudgetExceeded):
        evolve(config(population_size=10, max_evaluations=5), quadratic)


def test_genomes_stay_inside_bounds():
    result = evolve(config(), quadratic)
    for trial in result.trials:
        assert all(-1.0 <= g <= 1.0 for g in trial.genome)


def test_invalid_configuration_refused():
    with pytest.raises(ValueError):
        EvolutionConfig(genome_length=0)
    with pytest.raises(ValueError):
        EvolutionConfig(genome_length=2, elite_count=2, population_size=2)

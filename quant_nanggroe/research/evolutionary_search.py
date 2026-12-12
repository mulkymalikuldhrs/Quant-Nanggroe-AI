"""Deterministic evolutionary search over numeric strategy genomes.

Context
-------
AlphaEvolve-style program search is attractive for strategy discovery, but
QNA's governance forbids unrestricted in-process execution of mutated code
(``GeneLoader`` is default-deny with an allowlist). This module therefore
implements the *search* half only, over numeric parameter genomes, and calls a
caller-supplied fitness oracle. It never compiles, imports, or executes
generated code, never touches the broker, and never promotes a strategy.

What it guarantees
------------------
* **Determinism.** A fixed ``seed``, population, and budget produce the same
  sequence of evaluated genomes. Search results are reproducible evidence.
* **Complete trial record.** Every evaluated genome and fitness is returned in
  ``EvolutionResult.trials`` — not just the winner. Blueprint §12 requires all
  trials to be reported, so selection bias stays detectable.
* **Fail-closed evaluation.** A non-finite, non-numeric, or raising fitness
  returns no result; the search aborts rather than ranking garbage.
* **Bounded work.** ``max_evaluations`` is enforced; there is no unbounded loop.

The output is a *hypothesis candidate* for the normal research pipeline
(experiment contract → backtest → WFO → independent review). Finding a genome
here grants no lifecycle stage and no capital.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

FitnessFn = Callable[[Sequence[float]], float]


class EvolutionError(RuntimeError):
    """Base class for search failures."""


class EvaluationError(EvolutionError):
    """The fitness oracle returned something that cannot be ranked."""


class BudgetExceeded(EvolutionError):
    """The configured evaluation budget is smaller than one population."""


@dataclass(frozen=True)
class EvolutionConfig:
    genome_length: int
    population_size: int = 32
    generations: int = 20
    mutation_rate: float = 0.2
    mutation_scale: float = 0.25
    crossover_rate: float = 0.5
    elite_count: int = 2
    seed: int = 0
    max_evaluations: int = 5000
    bounds: Optional[tuple[float, float]] = None

    def __post_init__(self) -> None:
        if self.genome_length < 1:
            raise ValueError("genome_length must be >= 1")
        if self.population_size < 2:
            raise ValueError("population_size must be >= 2")
        if self.elite_count < 0 or self.elite_count >= self.population_size:
            raise ValueError("elite_count must be in [0, population_size)")
        if not (0.0 <= self.mutation_rate <= 1.0 and 0.0 <= self.crossover_rate <= 1.0):
            raise ValueError("rates must be in [0, 1]")
        if self.bounds is not None and self.bounds[0] >= self.bounds[1]:
            raise ValueError("bounds must be (low, high) with low < high")


@dataclass(frozen=True)
class Trial:
    generation: int
    genome: tuple[float, ...]
    fitness: float


@dataclass(frozen=True)
class EvolutionResult:
    best_genome: tuple[float, ...]
    best_fitness: float
    generations_run: int
    evaluations: int
    trials: tuple[Trial, ...]

    def ranked(self, top_n: int = 10) -> tuple[Trial, ...]:
        return tuple(sorted(self.trials, key=lambda t: t.fitness, reverse=True)[:top_n])


def _clamp(value: float, bounds: Optional[tuple[float, float]]) -> float:
    if bounds is None:
        return value
    low, high = bounds
    return min(high, max(low, value))


def _rank(fitness: object, genome: Sequence[float]) -> float:
    if isinstance(fitness, bool) or not isinstance(fitness, (int, float)):
        raise EvaluationError(f"fitness for {tuple(genome)!r} is not numeric: {fitness!r}")
    value = float(fitness)
    if not math.isfinite(value):
        raise EvaluationError(f"fitness for {tuple(genome)!r} is not finite: {value!r}")
    return value


def evolve(config: EvolutionConfig, fitness_fn: FitnessFn) -> EvolutionResult:
    """Run the search. Pure with respect to its inputs; the oracle may do I/O."""
    rng = random.Random(config.seed)
    bounds = config.bounds
    trials: list[Trial] = []
    evaluations = 0

    def evaluate(generation: int, genome: Sequence[float]) -> Trial:
        nonlocal evaluations
        if evaluations >= config.max_evaluations:
            raise BudgetExceeded(f"max_evaluations={config.max_evaluations} reached")
        value = _rank(fitness_fn(genome), genome)
        evaluations += 1
        trial = Trial(generation=generation, genome=tuple(genome), fitness=value)
        trials.append(trial)
        return trial

    def random_genome() -> tuple[float, ...]:
        return tuple(_clamp(rng.uniform(-1.0, 1.0), bounds) for _ in range(config.genome_length))

    def mutate(genome: Sequence[float]) -> tuple[float, ...]:
        genes = list(genome)
        for i in range(len(genes)):
            if rng.random() < config.mutation_rate:
                genes[i] = _clamp(genes[i] + rng.gauss(0.0, config.mutation_scale), bounds)
        return tuple(genes)

    def crossover(a: Sequence[float], b: Sequence[float]) -> tuple[float, ...]:
        if rng.random() >= config.crossover_rate:
            return tuple(a)
        return tuple(x if rng.random() < 0.5 else y for x, y in zip(a, b))

    for _ in range(config.population_size):
        evaluate(0, random_genome())
    best = max(trials, key=lambda t: t.fitness)
    generations_run = 1

    for generation in range(1, config.generations + 1):
        ranked = sorted((t for t in trials if t.generation == generation - 1), key=lambda t: t.fitness, reverse=True)
        elites = [t.genome for t in ranked[: config.elite_count]]
        next_population: list[tuple[float, ...]] = list(elites)
        while len(next_population) < config.population_size:
            parent_a = ranked[rng.randrange(len(ranked))].genome
            parent_b = ranked[rng.randrange(len(ranked))].genome
            next_population.append(mutate(crossover(parent_a, parent_b)))
        for genome in next_population:
            trial = evaluate(generation, genome)
            if trial.fitness > best.fitness:
                best = trial
        generations_run = generation + 1

    return EvolutionResult(
        best_genome=best.genome,
        best_fitness=best.fitness,
        generations_run=generations_run,
        evaluations=evaluations,
        trials=tuple(trials),
    )

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
LABELS = {"easy": "Лёгкая", "medium": "Средняя", "hard": "Сложная"}
LEVELS = {key: level for level, key in enumerate(LABELS, start=1)}
ALPHA = 0.05


def prepare_data(path):
    raw = pd.read_csv(path, dtype="string")
    data = raw.apply(lambda column: column.str.strip()).replace("", pd.NA)
    data = data.dropna().drop_duplicates(subset="question")
    data = data.loc[data["difficulty"].isin(LABELS)].reset_index(drop=True)
    data["length"] = data["question"].str.len()
    data["level"] = data["difficulty"].map(LEVELS)
    return data, len(raw)


def permutation_test(data, repetitions=9_999, seed=16):
    # Корреляция Спирмена равна корреляции Пирсона между рангами.
    ranks = data[["length", "level"]].rank()
    observed = ranks["length"].corr(ranks["level"])
    length_ranks, level_ranks = ranks.to_numpy().T
    centered_length = length_ranks - length_ranks.mean()
    centered_level = level_ranks - level_ranks.mean()
    denominator = np.linalg.norm(centered_length) * np.linalg.norm(centered_level)
    groups = list(data.groupby("category").indices.values())
    rng = np.random.default_rng(seed)
    shuffled = centered_level.copy()
    extreme = 0
    for _ in range(repetitions):
        for indices in groups:
            shuffled[indices] = rng.permutation(centered_level[indices])
        correlation = centered_length @ shuffled / denominator
        extreme += abs(correlation) >= abs(observed) - 1e-12
    return observed, (extreme + 1) / (repetitions + 1)


def make_plot(data):
    lengths = [data.loc[data["difficulty"].eq(key), "length"].to_numpy() for key in LABELS]
    fig, axis = plt.subplots(figsize=(8, 4.5), layout="constrained")
    axis.boxplot(
        lengths, patch_artist=True, showfliers=False,
        boxprops={"facecolor": "#d9e8f5", "edgecolor": "#295b84"},
        medianprops={"color": "#142b45", "linewidth": 2},
    )
    rng = np.random.default_rng(16)
    for index, values in enumerate(lengths, start=1):
        axis.scatter(index + rng.uniform(-0.15, 0.15, len(values)), values,
                     color="#295b84", alpha=0.75, s=22, zorder=3)
    axis.set_xticks(range(1, len(LABELS) + 1), LABELS.values())
    axis.set(xlabel="Сложность", ylabel="Длина вопроса, символов",
             title="Длина формулировок по уровням сложности")
    axis.grid(axis="y", alpha=0.25)
    axis.set_axisbelow(True)
    return fig


def run(path=ROOT / "questions.csv", plot=ROOT / "analysis" / "question_lengths.png"):
    data, original_count = prepare_data(path)
    print(f"Строк после подготовки — {len(data)} из {original_count}.")
    print(pd.crosstab(data["category"], data["difficulty"]).reindex(columns=list(LABELS))
          .rename(columns=LABELS).to_string())
    print()
    summary = data.groupby("difficulty")["length"].agg(["count", "min", "median", "max"])
    print(summary.reindex(LABELS).rename(index=LABELS, columns={
        "count": "число", "min": "минимум", "median": "медиана", "max": "максимум"
    }).to_string())
    correlation, p_value = permutation_test(data)
    print(f"Коэффициент Спирмена — {correlation:.3f}. p-значение — {p_value:.4f}.")
    decision = "H₀ отклоняется" if p_value < ALPHA else "оснований отклонить H₀ недостаточно"
    print(f"При α = {ALPHA} {decision}.")
    fig = make_plot(data)
    if plot is not None:
        fig.savefig(plot, dpi=160)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Анализ локальных вопросов квиза.")
    parser.add_argument("--data", type=Path, default=ROOT / "questions.csv")
    parser.add_argument("--plot", type=Path, default=ROOT / "analysis" / "question_lengths.png")
    args = parser.parse_args()
    plt.close(run(args.data, args.plot))

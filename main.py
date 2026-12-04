import json
import os
from math import exp, log, log1p
from pathlib import Path
from statistics import mean, median


VISIT_LIMIT = 25_000
DECAY = tuple(exp(-day / 12) for day in range(1, 31))


def platform_drift(games):
    established_count = sum(game["visits"] >= VISIT_LIMIT for game in games)
    complete = [game for game in games if all(game["daily_visits"])]
    established = [
        game["daily_visits"]
        for game in complete
        if game["visits"] >= VISIT_LIMIT and game["days_since_release"] >= 60
    ]
    histories = established if len(established) >= 15 else [
        game["daily_visits"] for game in complete
    ]
    shifts = [log(median(history[-5:]) / median(history[:5])) for history in histories]
    return median(shifts) if shifts else 0.0, established_count < 3


def clamp(value, low, high):
    return max(low, min(high, value))


def daily_growth(history):
    logs = [log1p(visits) for visits in history[-10:]]
    midpoint = (len(logs) - 1) / 2
    offsets = [day - midpoint for day in range(len(logs))]
    slope = sum(offset * value for offset, value in zip(offsets, logs))
    slope /= sum(offset ** 2 for offset in offsets)
    return clamp(slope, -0.15, 0.20)


def candidate(game, drift):
    daily = game["daily_visits"]
    start = next((day for day, visits in enumerate(daily) if visits > 0), len(daily))
    history = daily[start:]
    if not history:
        return None

    visits = game["visits"]
    favorite_ratio = game["favorites"] / max(visits, 1)
    favorites = clamp(favorite_ratio / 0.06, 0.3, 2.0)
    session = clamp(game["avg_session_min"] / 15, 0.4, 2.0)
    quality = favorites ** 0.7 * session ** 0.3
    log_quality = log(quality)

    recent_median = median(history[-7:])
    peak = max(history)
    spike = recent_median > 0 and peak > 4 * recent_median and peak in daily[-7:]
    if len(history) < 4 or game["days_since_release"] <= 5:
        level = mean(history)
        growth = 0.08 * log_quality + 0.04
    else:
        cap = 3 * recent_median if recent_median else peak
        cleaned = [min(value, cap) for value in history]
        level = mean(cleaned[-3:])
        growth = daily_growth(cleaned)

    projected = 0.0
    cumulative_growth = 0.0
    for factor in DECAY:
        cumulative_growth += growth * factor + drift / 7
        projected += level * exp(cumulative_growth)
    ratio = (visits + projected) / 100_000
    score = log(ratio) + 0.5 * log_quality - 0.3 * spike
    return -score, game["id"], ratio


def rank_games(games):
    games = [
        game for game in games
        if isinstance(game, dict)
        and isinstance(game.get("id"), str)
        and type(game.get("visits")) is int
        and type(game.get("days_since_release")) is int
        and isinstance(game.get("daily_visits"), list)
        and game["daily_visits"]
        and all(type(visits) is int and visits >= 0 for visits in game["daily_visits"])
    ]
    drift, small = platform_drift(games)
    if not small and drift < -0.1550:
        return []

    ranked = []
    for game in games:
        if game["visits"] < VISIT_LIMIT:
            try:
                row = candidate(game, drift)
            except (KeyError, TypeError, ValueError, ArithmeticError):
                continue
            if row is not None:
                ranked.append(row)
    ranked.sort()
    if not small and drift >= 0.1234:
        return [game_id for _, game_id, _ in ranked[:10]]

    if small or drift >= -0.0099:
        threshold, limit, minimum = 0.5, 6, 3
    else:
        threshold, limit, minimum = 0.6, 3, 1
    picks = [game_id for _, game_id, ratio in ranked if ratio >= threshold]
    if len(picks) < minimum:
        return [game_id for _, game_id, _ in ranked[:minimum]]
    return picks[:limit]


def main():
    source = Path(os.getenv("MAKEFUN_INPUT_DIR") or "/input")
    destination = Path(os.getenv("MAKEFUN_OUTPUT_DIR") or "/output")
    destination.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.glob("*.in")):
        try:
            games = json.loads(path.read_text(encoding="utf-8-sig"))["games"]
        except (OSError, ValueError, KeyError, TypeError):
            games = []
        result = json.dumps({"ranked": rank_games(games)})
        (destination / path.with_suffix(".out").name).write_text(result + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

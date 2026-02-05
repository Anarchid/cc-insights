"""
Aggregator - combines facets into aggregate statistics and distributions.

Prepares data for the synthesizer by computing:
- Distributions across categorical dimensions
- Numeric aggregates (means, totals)
- Groupings by project, model, time period
- Notable outliers and patterns
"""

import json
from pathlib import Path
from collections import Counter, defaultdict
from dataclasses import dataclass, field, asdict
from typing import Optional
from datetime import datetime


@dataclass
class ValenceAggregate:
    """Aggregated valence statistics."""

    # User valence distributions
    user_moods: dict[str, int] = field(default_factory=dict)
    user_modes: dict[str, int] = field(default_factory=dict)

    # User valence totals
    total_frustration: int = 0
    total_enthusiasm: int = 0
    total_trust: int = 0

    # Assistant valence distributions
    assistant_engagement: dict[str, int] = field(default_factory=dict)
    assistant_initiative: dict[str, int] = field(default_factory=dict)
    assistant_hedging: dict[str, int] = field(default_factory=dict)
    assistant_depth: dict[str, int] = field(default_factory=dict)

    # Assistant flags
    sessions_with_caution: int = 0
    sessions_with_confusion: int = 0

    # Dynamics
    alignment: dict[str, int] = field(default_factory=dict)
    power_balance: dict[str, int] = field(default_factory=dict)
    total_repairs: int = 0

    # Outcomes
    outcomes: dict[str, int] = field(default_factory=dict)


@dataclass
class ProjectAggregate:
    """Per-project statistics."""

    project: str
    session_count: int = 0
    total_turns: int = 0

    # Tool usage
    tools_used: dict[str, int] = field(default_factory=dict)

    # Valence summary
    avg_frustration: float = 0.0
    avg_enthusiasm: float = 0.0
    dominant_mood: str = ""
    dominant_mode: str = ""

    # Outcomes
    achieved: int = 0
    partial: int = 0
    unclear: int = 0

    # Goals
    goal_categories: dict[str, int] = field(default_factory=dict)


@dataclass
class ModelAggregate:
    """Per-model statistics."""

    model: str
    session_count: int = 0

    # Valence
    avg_frustration: float = 0.0
    avg_enthusiasm: float = 0.0
    avg_trust: float = 0.0

    # Engagement distribution
    engagement: dict[str, int] = field(default_factory=dict)

    # Outcomes
    outcomes: dict[str, int] = field(default_factory=dict)


@dataclass
class InsightsAggregate:
    """Complete aggregated insights."""

    # Metadata
    facet_count: int = 0
    date_range_start: str = ""
    date_range_end: str = ""

    # Overall valence
    valence: ValenceAggregate = field(default_factory=ValenceAggregate)

    # Per-project breakdown
    projects: list[ProjectAggregate] = field(default_factory=list)

    # Per-model breakdown
    models: list[ModelAggregate] = field(default_factory=list)

    # Goal categories across all sessions
    goal_categories: dict[str, int] = field(default_factory=dict)

    # Notable sessions
    notable_moments: list[dict] = field(default_factory=list)
    friction_summary: list[str] = field(default_factory=list)
    creative_moves: list[str] = field(default_factory=list)

    # Tone shifts observed
    tone_shifts: list[str] = field(default_factory=list)


def load_facets(facets_dir: Path) -> list[dict]:
    """Load all facets from directory."""
    facets = []
    for f in sorted(facets_dir.glob("*.json")):
        with open(f) as fp:
            facets.append(json.load(fp))
    return facets


def aggregate_valence(facets: list[dict]) -> ValenceAggregate:
    """Aggregate valence across all facets."""

    agg = ValenceAggregate()

    for f in facets:
        uv = f.get("user_valence", {})
        av = f.get("assistant_valence", {})
        dyn = f.get("dynamics", {})

        # User distributions
        mood = uv.get("apparent_mood", "unknown")
        mode = uv.get("mode", "unknown")
        agg.user_moods[mood] = agg.user_moods.get(mood, 0) + 1
        agg.user_modes[mode] = agg.user_modes.get(mode, 0) + 1

        # User totals
        agg.total_frustration += uv.get("frustration_markers", 0)
        agg.total_enthusiasm += uv.get("enthusiasm_markers", 0)
        agg.total_trust += uv.get("trust_gestures", 0)

        # Assistant distributions
        eng = av.get("engagement_quality", "unknown")
        init = av.get("initiative_level", "unknown")
        hedge = av.get("hedging_frequency", "unknown")
        depth = av.get("explanation_depth", "unknown")

        agg.assistant_engagement[eng] = agg.assistant_engagement.get(eng, 0) + 1
        agg.assistant_initiative[init] = agg.assistant_initiative.get(init, 0) + 1
        agg.assistant_hedging[hedge] = agg.assistant_hedging.get(hedge, 0) + 1
        agg.assistant_depth[depth] = agg.assistant_depth.get(depth, 0) + 1

        # Assistant flags
        if av.get("visible_caution"):
            agg.sessions_with_caution += 1
        if av.get("apparent_confusion"):
            agg.sessions_with_confusion += 1

        # Dynamics
        align = dyn.get("alignment", "unknown")
        balance = dyn.get("power_balance", "unknown")
        agg.alignment[align] = agg.alignment.get(align, 0) + 1
        agg.power_balance[balance] = agg.power_balance.get(balance, 0) + 1
        agg.total_repairs += dyn.get("repair_events", 0)

        # Outcomes
        outcome = f.get("outcome", "unknown")
        agg.outcomes[outcome] = agg.outcomes.get(outcome, 0) + 1

    return agg


def aggregate_by_project(facets: list[dict]) -> list[ProjectAggregate]:
    """Aggregate statistics per project."""

    project_data = defaultdict(lambda: {
        "sessions": [],
        "tools": Counter(),
        "goals": Counter(),
        "moods": Counter(),
        "modes": Counter(),
    })

    for f in facets:
        proj = f.get("project", "unknown")
        project_data[proj]["sessions"].append(f)

        # Tools
        for tool, count in f.get("tools_used", {}).items():
            project_data[proj]["tools"][tool] += count

        # Goals
        for cat in f.get("goal_categories", []):
            project_data[proj]["goals"][cat] += 1

        # Moods/modes
        uv = f.get("user_valence", {})
        project_data[proj]["moods"][uv.get("apparent_mood", "unknown")] += 1
        project_data[proj]["modes"][uv.get("mode", "unknown")] += 1

    aggregates = []
    for proj, data in sorted(project_data.items(), key=lambda x: -len(x[1]["sessions"])):
        sessions = data["sessions"]
        n = len(sessions)

        # Compute averages
        total_frust = sum(s.get("user_valence", {}).get("frustration_markers", 0) for s in sessions)
        total_enth = sum(s.get("user_valence", {}).get("enthusiasm_markers", 0) for s in sessions)

        # Count outcomes
        outcomes = Counter(s.get("outcome", "unknown") for s in sessions)

        agg = ProjectAggregate(
            project=proj,
            session_count=n,
            total_turns=sum(s.get("turn_count", 0) for s in sessions),
            tools_used=dict(data["tools"].most_common(10)),
            avg_frustration=round(total_frust / n, 2) if n else 0,
            avg_enthusiasm=round(total_enth / n, 2) if n else 0,
            dominant_mood=data["moods"].most_common(1)[0][0] if data["moods"] else "",
            dominant_mode=data["modes"].most_common(1)[0][0] if data["modes"] else "",
            achieved=outcomes.get("achieved", 0),
            partial=outcomes.get("partial", 0),
            unclear=outcomes.get("unclear", 0),
            goal_categories=dict(data["goals"].most_common(10)),
        )
        aggregates.append(agg)

    return aggregates


def aggregate_by_model(facets: list[dict]) -> list[ModelAggregate]:
    """Aggregate statistics per model."""

    model_data = defaultdict(list)

    for f in facets:
        model = f.get("model_primary", "unknown")
        # Normalize model names
        if "opus" in model.lower():
            model_key = "opus"
        elif "sonnet" in model.lower():
            model_key = "sonnet"
        elif "haiku" in model.lower():
            model_key = "haiku"
        else:
            model_key = model
        model_data[model_key].append(f)

    aggregates = []
    for model, sessions in sorted(model_data.items(), key=lambda x: -len(x[1])):
        n = len(sessions)

        total_frust = sum(s.get("user_valence", {}).get("frustration_markers", 0) for s in sessions)
        total_enth = sum(s.get("user_valence", {}).get("enthusiasm_markers", 0) for s in sessions)
        total_trust = sum(s.get("user_valence", {}).get("trust_gestures", 0) for s in sessions)

        engagement = Counter(s.get("assistant_valence", {}).get("engagement_quality", "unknown") for s in sessions)
        outcomes = Counter(s.get("outcome", "unknown") for s in sessions)

        agg = ModelAggregate(
            model=model,
            session_count=n,
            avg_frustration=round(total_frust / n, 2) if n else 0,
            avg_enthusiasm=round(total_enth / n, 2) if n else 0,
            avg_trust=round(total_trust / n, 2) if n else 0,
            engagement=dict(engagement),
            outcomes=dict(outcomes),
        )
        aggregates.append(agg)

    return aggregates


def collect_notable_content(facets: list[dict]) -> tuple[list[dict], list[str], list[str], list[str]]:
    """Collect notable moments, friction, creative moves, and tone shifts."""

    notable = []
    frictions = []
    creative = []
    tone_shifts = []

    for f in facets:
        # Notable moments
        moment = f.get("notable_moment", "")
        if moment and len(moment) > 20:
            notable.append({
                "project": f.get("project", ""),
                "moment": moment,
                "summary": f.get("brief_summary", ""),
            })

        # Friction
        for friction in f.get("user_valence", {}).get("friction_moments", []):
            if friction and len(friction) > 10:
                frictions.append(friction)

        # Creative moves
        for move in f.get("assistant_valence", {}).get("creative_moves", []):
            if move and len(move) > 10:
                creative.append(move)

        # Tone shifts
        for shift in f.get("dynamics", {}).get("tone_shifts", []):
            if shift and len(shift) > 10:
                tone_shifts.append(shift)

    return notable, frictions, creative, tone_shifts


def aggregate_all(facets_dir: Path) -> InsightsAggregate:
    """Build complete aggregate from facets directory."""

    facets = load_facets(facets_dir)

    if not facets:
        return InsightsAggregate()

    # Collect goal categories
    goal_cats = Counter()
    for f in facets:
        for cat in f.get("goal_categories", []):
            goal_cats[cat] += 1

    # Collect notable content
    notable, frictions, creative, tone_shifts = collect_notable_content(facets)

    # Build aggregate
    agg = InsightsAggregate(
        facet_count=len(facets),
        date_range_start="2025-09-28",  # From history analysis
        date_range_end="2026-02-05",
        valence=aggregate_valence(facets),
        projects=aggregate_by_project(facets),
        models=aggregate_by_model(facets),
        goal_categories=dict(goal_cats.most_common(20)),
        notable_moments=notable[:20],  # Cap for synthesis
        friction_summary=frictions[:30],
        creative_moves=creative[:30],
        tone_shifts=tone_shifts[:20],
    )

    return agg


def print_summary(agg: InsightsAggregate):
    """Print a human-readable summary."""

    print(f"═══ INSIGHTS AGGREGATE ═══")
    print(f"Sessions: {agg.facet_count} | Range: {agg.date_range_start} → {agg.date_range_end}")
    print()

    v = agg.valence
    n = agg.facet_count

    print("─── USER VALENCE ───")
    print(f"Moods:  {dict(sorted(v.user_moods.items(), key=lambda x: -x[1]))}")
    print(f"Modes:  {dict(sorted(v.user_modes.items(), key=lambda x: -x[1]))}")
    print(f"Markers: frustration={v.total_frustration} ({v.total_frustration/n:.1f}/sess) | "
          f"enthusiasm={v.total_enthusiasm} ({v.total_enthusiasm/n:.1f}/sess) | "
          f"trust={v.total_trust} ({v.total_trust/n:.1f}/sess)")
    print()

    print("─── ASSISTANT VALENCE ───")
    print(f"Engagement: {dict(sorted(v.assistant_engagement.items(), key=lambda x: -x[1]))}")
    print(f"Initiative: {dict(sorted(v.assistant_initiative.items(), key=lambda x: -x[1]))}")
    print(f"Caution shown: {v.sessions_with_caution} sessions | Confusion: {v.sessions_with_confusion} sessions")
    print()

    print("─── DYNAMICS ───")
    print(f"Alignment: {dict(sorted(v.alignment.items(), key=lambda x: -x[1]))}")
    print(f"Power balance: {dict(sorted(v.power_balance.items(), key=lambda x: -x[1]))}")
    print(f"Repair events: {v.total_repairs} ({v.total_repairs/n:.1f}/sess)")
    print()

    print("─── OUTCOMES ───")
    print(f"{dict(sorted(v.outcomes.items(), key=lambda x: -x[1]))}")
    print()

    print("─── TOP PROJECTS ───")
    for p in agg.projects[:5]:
        print(f"  {p.project}: {p.session_count} sessions, {p.dominant_mood} mood, "
              f"achieved={p.achieved}/partial={p.partial}/unclear={p.unclear}")
    print()

    print("─── BY MODEL ───")
    for m in agg.models:
        print(f"  {m.model}: {m.session_count} sessions, "
              f"frust={m.avg_frustration:.1f} enth={m.avg_enthusiasm:.1f} trust={m.avg_trust:.1f}")
    print()

    print("─── TOP GOAL CATEGORIES ───")
    for cat, count in list(agg.goal_categories.items())[:10]:
        print(f"  {cat}: {count}")
    print()

    print(f"─── NOTABLE ({len(agg.notable_moments)}) ───")
    for n in agg.notable_moments[:3]:
        print(f"  [{n['project']}] {n['moment'][:100]}...")
    print()

    print(f"─── FRICTION ({len(agg.friction_summary)}) ───")
    for f in agg.friction_summary[:5]:
        print(f"  • {f[:80]}...")
    print()

    print(f"─── CREATIVE MOVES ({len(agg.creative_moves)}) ───")
    for c in agg.creative_moves[:5]:
        print(f"  • {c[:80]}...")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Aggregate facets into insights")
    parser.add_argument("--facets", "-f", type=Path, required=True, help="Facets directory")
    parser.add_argument("--output", "-o", type=Path, help="Output JSON file")
    parser.add_argument("--quiet", "-q", action="store_true", help="Suppress summary output")

    args = parser.parse_args()

    agg = aggregate_all(args.facets)

    if not args.quiet:
        print_summary(agg)

    if args.output:
        with open(args.output, "w") as f:
            json.dump(asdict(agg), f, indent=2)
        print(f"\nSaved to {args.output}")

"""
Synthesizer - generates narrative insights from aggregated data.

Uses an LLM to transform statistics into human-readable prose with
psychological depth and relational insights.
"""

import json
import os
from pathlib import Path
from dataclasses import asdict
from typing import Literal, Optional

from aggregator import InsightsAggregate, aggregate_all


SYNTHESIS_PROMPT = """You are analyzing aggregated data from {facet_count} Claude Code sessions spanning {date_range_start} to {date_range_end}.

Your task is to write a reflective, psychologically-informed narrative about this human-AI collaboration history. This is NOT a product usage report - it's an exploration of relational dynamics, working patterns, and the texture of collaboration.

## Aggregate Data

### User Valence
- Moods: {user_moods}
- Modes: {user_modes}
- Markers: {frustration} frustrations, {enthusiasm} enthusiasms, {trust} trust gestures
- Per-session averages: frust={avg_frust:.1f}, enth={avg_enth:.1f}, trust={avg_trust:.1f}

### Assistant Valence
- Engagement: {assistant_engagement}
- Initiative: {assistant_initiative}
- Hedging frequency: {assistant_hedging}
- Explanation depth: {assistant_depth}
- Sessions with visible caution: {caution_count}
- Sessions with apparent confusion: {confusion_count}

### Dynamics
- Alignment: {alignment}
- Power balance: {power_balance}
- Total repair events: {repairs}

### Outcomes
{outcomes}

### Top Projects
{projects_summary}

### By Model
{models_summary}

### Top Goal Categories
{goal_categories}

### Sample Notable Moments
{notable_moments}

### Friction Points Observed
{friction_summary}

### Creative Moves by Claude
{creative_moves}

### Tone Shifts Observed
{tone_shifts}

---

## Writing Guidelines

Write a narrative (800-1200 words) that:

1. **Opens with the relational character** - What kind of collaboration is this? Not "user uses tool" but the texture of working together.

2. **Explores the valence patterns** - What does the mood/mode distribution reveal? The bimodal engagement (deeply invested vs perfunctory)? The enthusiasm:frustration ratio?

3. **Considers the user's working style** - Exploratory vs directive modes, when they trust Claude's judgment, what triggers frustration.

4. **Reflects on Claude's behavior patterns** - Initiative levels, when caution appears, creative contributions, repair attempts.

5. **Identifies the relational dynamics** - Power balance, alignment patterns, how friction gets resolved.

6. **Notes project-specific textures** - How does the collaboration differ across projects?

7. **Synthesizes psychological insights** - What does this history reveal about the human-AI working relationship? Growth patterns? Trust development?

8. **Closes with forward-looking reflection** - What patterns could evolve? What's working well?

Tone: Reflective, honest, psychologically sophisticated. Avoid corporate-speak, avoid excessive praise. Be specific with numbers where meaningful. Use "you" for the user, "Claude" for the assistant.

Do NOT use headers/sections - write flowing prose with natural paragraph breaks."""


def format_for_synthesis(agg: InsightsAggregate) -> dict:
    """Format aggregate data for the synthesis prompt."""

    v = agg.valence
    n = agg.facet_count

    # Projects summary
    projects_lines = []
    for p in agg.projects[:7]:
        projects_lines.append(
            f"- {p.project}: {p.session_count} sessions, {p.dominant_mood} mood, "
            f"outcomes: {p.achieved} achieved / {p.partial} partial / {p.unclear} unclear"
        )

    # Models summary
    models_lines = []
    for m in agg.models:
        models_lines.append(
            f"- {m.model}: {m.session_count} sessions, "
            f"avg frustration={m.avg_frustration}, enthusiasm={m.avg_enthusiasm}, trust={m.avg_trust}"
        )

    # Notable moments
    notable_lines = [f"- {n['moment']}" for n in agg.notable_moments[:8]]

    # Friction
    friction_lines = [f"- {f}" for f in agg.friction_summary[:10]]

    # Creative moves
    creative_lines = [f"- {c}" for c in agg.creative_moves[:10]]

    # Tone shifts
    tone_lines = [f"- {t}" for t in agg.tone_shifts[:8]]

    return {
        "facet_count": n,
        "date_range_start": agg.date_range_start,
        "date_range_end": agg.date_range_end,
        "user_moods": json.dumps(v.user_moods),
        "user_modes": json.dumps(v.user_modes),
        "frustration": v.total_frustration,
        "enthusiasm": v.total_enthusiasm,
        "trust": v.total_trust,
        "avg_frust": v.total_frustration / n if n else 0,
        "avg_enth": v.total_enthusiasm / n if n else 0,
        "avg_trust": v.total_trust / n if n else 0,
        "assistant_engagement": json.dumps(v.assistant_engagement),
        "assistant_initiative": json.dumps(v.assistant_initiative),
        "assistant_hedging": json.dumps(v.assistant_hedging),
        "assistant_depth": json.dumps(v.assistant_depth),
        "caution_count": v.sessions_with_caution,
        "confusion_count": v.sessions_with_confusion,
        "alignment": json.dumps(v.alignment),
        "power_balance": json.dumps(v.power_balance),
        "repairs": v.total_repairs,
        "outcomes": json.dumps(v.outcomes),
        "projects_summary": "\n".join(projects_lines),
        "models_summary": "\n".join(models_lines),
        "goal_categories": json.dumps(agg.goal_categories),
        "notable_moments": "\n".join(notable_lines) or "None recorded",
        "friction_summary": "\n".join(friction_lines) or "None recorded",
        "creative_moves": "\n".join(creative_lines) or "None recorded",
        "tone_shifts": "\n".join(tone_lines) or "None recorded",
    }


def synthesize_anthropic(
    agg: InsightsAggregate,
    model: str = "claude-sonnet-4-20250514",
    api_key: Optional[str] = None,
) -> str:
    """Generate narrative synthesis using Anthropic API."""

    import anthropic

    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not set")

    client = anthropic.Anthropic(api_key=api_key)

    prompt_data = format_for_synthesis(agg)
    prompt = SYNTHESIS_PROMPT.format(**prompt_data)

    response = client.messages.create(
        model=model,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )

    return response.content[0].text


def generate_report(
    agg: InsightsAggregate,
    narrative: str,
    output_path: Path,
):
    """Generate an HTML report combining stats and narrative."""

    v = agg.valence
    n = agg.facet_count

    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>CC Insights Report</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            max-width: 900px;
            margin: 40px auto;
            padding: 20px;
            background: #1a1a2e;
            color: #eee;
            line-height: 1.6;
        }}
        h1 {{ color: #7c3aed; border-bottom: 2px solid #7c3aed; padding-bottom: 10px; }}
        h2 {{ color: #a78bfa; margin-top: 40px; }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin: 20px 0;
        }}
        .stat-card {{
            background: #252542;
            padding: 20px;
            border-radius: 8px;
            border-left: 4px solid #7c3aed;
        }}
        .stat-value {{ font-size: 2em; color: #7c3aed; }}
        .stat-label {{ color: #888; font-size: 0.9em; }}
        .narrative {{
            background: #252542;
            padding: 30px;
            border-radius: 8px;
            margin: 30px 0;
            font-size: 1.05em;
        }}
        .narrative p {{ margin: 1em 0; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #333;
        }}
        th {{ color: #7c3aed; }}
        .bar {{
            background: #7c3aed;
            height: 8px;
            border-radius: 4px;
        }}
        .meta {{ color: #666; font-size: 0.9em; margin-top: 40px; }}
    </style>
</head>
<body>
    <h1>Claude Code Insights</h1>
    <p style="color: #888;">{agg.date_range_start} → {agg.date_range_end} · {n} sessions analyzed</p>

    <div class="stats-grid">
        <div class="stat-card">
            <div class="stat-value">{v.total_enthusiasm}</div>
            <div class="stat-label">Enthusiasm markers</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">{v.total_frustration}</div>
            <div class="stat-label">Frustration markers</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">{v.total_trust}</div>
            <div class="stat-label">Trust gestures</div>
        </div>
        <div class="stat-card">
            <div class="stat-value">{v.total_repairs}</div>
            <div class="stat-label">Repair events</div>
        </div>
    </div>

    <h2>Narrative</h2>
    <div class="narrative">
        {"".join(f"<p>{p}</p>" for p in narrative.split(chr(10)+chr(10)) if p.strip())}
    </div>

    <h2>User Valence</h2>
    <table>
        <tr><th>Mood</th><th>Count</th><th></th></tr>
        {"".join(f'<tr><td>{k}</td><td>{v}</td><td><div class="bar" style="width: {v*3}px"></div></td></tr>' for k, v in sorted(agg.valence.user_moods.items(), key=lambda x: -x[1]))}
    </table>

    <h2>Assistant Engagement</h2>
    <table>
        <tr><th>Level</th><th>Count</th><th></th></tr>
        {"".join(f'<tr><td>{k}</td><td>{v}</td><td><div class="bar" style="width: {v*3}px"></div></td></tr>' for k, v in sorted(agg.valence.assistant_engagement.items(), key=lambda x: -x[1]))}
    </table>

    <h2>Projects</h2>
    <table>
        <tr><th>Project</th><th>Sessions</th><th>Mood</th><th>Achieved</th></tr>
        {"".join(f'<tr><td>{p.project}</td><td>{p.session_count}</td><td>{p.dominant_mood}</td><td>{p.achieved}/{p.session_count}</td></tr>' for p in agg.projects[:10])}
    </table>

    <h2>Goal Categories</h2>
    <table>
        <tr><th>Category</th><th>Count</th></tr>
        {"".join(f'<tr><td>{k}</td><td>{v}</td></tr>' for k, v in list(agg.goal_categories.items())[:15])}
    </table>

    <p class="meta">Generated by cc-insights · Facet extraction: Haiku 3.5 · Synthesis: Sonnet 4</p>
</body>
</html>"""

    output_path.write_text(html)
    return output_path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Synthesize narrative from aggregate")
    parser.add_argument("--facets", "-f", type=Path, required=True, help="Facets directory")
    parser.add_argument("--output", "-o", type=Path, help="Output HTML file")
    parser.add_argument("--aggregate", "-a", type=Path, help="Pre-computed aggregate JSON")
    parser.add_argument("--model", "-m", default="claude-sonnet-4-20250514", help="Model for synthesis")
    parser.add_argument("--narrative-only", action="store_true", help="Print narrative only, no HTML")

    args = parser.parse_args()

    # Load or compute aggregate
    if args.aggregate and args.aggregate.exists():
        with open(args.aggregate) as f:
            agg_data = json.load(f)
        # Reconstruct aggregate object
        from aggregator import ValenceAggregate, ProjectAggregate, ModelAggregate
        agg = InsightsAggregate(
            facet_count=agg_data["facet_count"],
            date_range_start=agg_data["date_range_start"],
            date_range_end=agg_data["date_range_end"],
            valence=ValenceAggregate(**agg_data["valence"]),
            projects=[ProjectAggregate(**p) for p in agg_data["projects"]],
            models=[ModelAggregate(**m) for m in agg_data["models"]],
            goal_categories=agg_data["goal_categories"],
            notable_moments=agg_data["notable_moments"],
            friction_summary=agg_data["friction_summary"],
            creative_moves=agg_data["creative_moves"],
            tone_shifts=agg_data["tone_shifts"],
        )
    else:
        agg = aggregate_all(args.facets)

    print("Generating narrative synthesis...")
    narrative = synthesize_anthropic(agg, model=args.model)

    if args.narrative_only:
        print("\n" + "="*60 + "\n")
        print(narrative)
    else:
        output = args.output or Path("../data/report.html")
        report_path = generate_report(agg, narrative, output)
        print(f"\nReport saved to: {report_path}")
        print("\nNarrative preview:")
        print("-" * 40)
        print(narrative[:1000] + "...")

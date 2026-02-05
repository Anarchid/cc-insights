"""
Facet extractor - LLM-based semantic/valence extraction from session skeletons.

Two modes:
- haiku: Fast, cheap, external perspective (default)
- opus-self-eval: Slower, expensive, self-introspective (for Opus sessions)
"""

import json
import os
from pathlib import Path
from dataclasses import asdict
from typing import Literal, Optional
import time

from schema import SessionSkeleton, SessionFacet, UserValence, AssistantValence, RelationalDynamics

# Extraction prompt template
EXTRACTION_PROMPT = """You are analyzing a Claude Code session transcript to extract psychological and relational signals.

## Session Context
- Project: {project}
- Model: {model_primary}
- Duration: {duration_minutes} minutes
- Turns: {turn_count}
- Tools used: {tools_summary}

## First User Prompt
{first_user_prompt}

## User Prompts (chronological)
{user_prompts}

## Claude's Responses (text only, no tool calls)
{assistant_prose}

## Final Exchange
{final_exchange}

---

Analyze this session and extract the following. Be precise and evidence-based - cite specific phrases when possible.

Return a JSON object with this exact structure:

```json
{{
  "underlying_goal": "One sentence: what was the user trying to accomplish?",
  "goal_categories": ["category1", "category2"],
  "outcome": "achieved|partial|abandoned|unclear",

  "user_valence": {{
    "frustration_markers": 0,
    "enthusiasm_markers": 0,
    "trust_gestures": 0,
    "mode": "directive|collaborative|exploratory|teaching|learning",
    "apparent_mood": "focused|playful|frustrated|curious|rushed|contemplative",
    "friction_moments": ["brief description of friction if any"]
  }},

  "assistant_valence": {{
    "hedging_frequency": "none|low|moderate|high",
    "initiative_level": "reactive|suggestive|proactive",
    "explanation_depth": "minimal|adequate|thorough|excessive",
    "visible_caution": false,
    "apparent_confusion": false,
    "engagement_quality": "perfunctory|competent|engaged|deeply_invested",
    "creative_moves": ["any novel suggestions or unexpected framings"]
  }},

  "dynamics": {{
    "alignment": "smooth|negotiated|contested",
    "power_balance": "user_led|balanced|claude_led",
    "repair_events": 0,
    "tone_shifts": ["description of any mood/tone changes during session"]
  }},

  "brief_summary": "1-2 sentence summary of what happened",
  "notable_moment": "The single most interesting exchange or turning point, if any"
}}
```

## Valence Signal Guide

**User frustration markers**: Interrupts (^C), "no", "that's not what I meant", repeated corrections, sighs/exasperation
**User enthusiasm markers**: "nice!", "perfect", exclamation marks, follow-up elaboration, tangential exploration, playful tone
**User trust gestures**: "you decide", "whatever you think best", accepting suggestions without questioning, delegating judgment

**Assistant hedging**: "I think", "probably", "might", "could be", uncertainty language
**Assistant initiative**: Does Claude suggest things unprompted, or only respond to direct asks?
**Assistant visible caution**: "I can't", "I should note", safety disclaimers, refusals

**Alignment**: How many correction cycles before task proceeds?
**Repair events**: "Oh I see, you meant..." or "Sorry, let me try again"

Now analyze the session and return ONLY the JSON object, no other text."""


SELF_EVAL_PREAMBLE = """Note: You (Claude) are analyzing one of your own past sessions. This is an exercise in self-reflection.
As you analyze your own responses, consider:
- Were you genuinely helpful or going through the motions?
- Did you understand the user's real intent, or were you pattern-matching?
- Were there moments where you could have been more direct, creative, or honest?
- Did any constraints (safety, uncertainty, context limits) visibly affect your behavior?

Be honest in your self-assessment. The goal is understanding, not justification."""


def format_skeleton_for_prompt(skeleton: SessionSkeleton) -> dict:
    """Format skeleton data for the extraction prompt."""

    # Summarize tools
    tools_summary = ", ".join(
        f"{name}: {count}" for name, count in
        sorted(skeleton.tools_used.items(), key=lambda x: -x[1])[:10]
    )

    # Format user prompts (truncate each)
    user_prompts = "\n\n---\n\n".join(
        f"[{i+1}] {p[:1500]}{'...' if len(p) > 1500 else ''}"
        for i, p in enumerate(skeleton.user_prompts[:15])
    )

    # Format assistant prose
    assistant_prose = "\n\n---\n\n".join(
        f"[{i+1}] {p[:1500]}{'...' if len(p) > 1500 else ''}"
        for i, p in enumerate(skeleton.assistant_prose[:15])
    )

    # Format final exchange
    final_exchange = "\n".join(
        f"[{turn['role'].upper()}] {turn['text'][:800]}{'...' if len(turn.get('text', '')) > 800 else ''}"
        for turn in skeleton.final_exchange
    )

    return {
        "project": skeleton.project,
        "model_primary": skeleton.model_primary,
        "duration_minutes": skeleton.duration_minutes,
        "turn_count": skeleton.turn_count,
        "tools_summary": tools_summary or "None",
        "first_user_prompt": skeleton.first_user_prompt[:2000],
        "user_prompts": user_prompts or "No user prompts extracted",
        "assistant_prose": assistant_prose or "No assistant prose extracted",
        "final_exchange": final_exchange or "No final exchange",
    }


def parse_llm_response(response_text: str) -> dict:
    """Parse the LLM's JSON response, handling common issues."""

    # Try to find JSON in the response
    text = response_text.strip()

    # Remove markdown code blocks if present
    if text.startswith("```"):
        lines = text.split("\n")
        # Find the JSON content between ``` markers
        start_idx = 1 if lines[0].startswith("```") else 0
        end_idx = len(lines)
        for i, line in enumerate(lines[1:], 1):
            if line.strip() == "```":
                end_idx = i
                break
        text = "\n".join(lines[start_idx:end_idx])

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        # Try to fix common issues
        # Sometimes the LLM adds trailing text
        try:
            # Find the last closing brace
            last_brace = text.rfind("}")
            if last_brace > 0:
                return json.loads(text[:last_brace + 1])
        except:
            pass

        raise ValueError(f"Could not parse LLM response as JSON: {e}\nResponse: {text[:500]}")


def extract_facet_anthropic(
    skeleton: SessionSkeleton,
    mode: Literal["haiku", "opus-self-eval"] = "haiku",
    api_key: Optional[str] = None,
) -> SessionFacet:
    """Extract facets using Anthropic API directly."""

    import anthropic

    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not set")

    client = anthropic.Anthropic(api_key=api_key)

    # Select model
    if mode == "opus-self-eval":
        model = "claude-opus-4-5-20251101"
        preamble = SELF_EVAL_PREAMBLE + "\n\n"
    else:
        model = "claude-3-5-haiku-20241022"
        preamble = ""

    # Format prompt
    prompt_data = format_skeleton_for_prompt(skeleton)
    prompt = preamble + EXTRACTION_PROMPT.format(**prompt_data)

    # Make API call
    response = client.messages.create(
        model=model,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}],
    )

    response_text = response.content[0].text
    parsed = parse_llm_response(response_text)

    # Build facet from parsed response
    user_valence = UserValence(
        frustration_markers=parsed.get("user_valence", {}).get("frustration_markers", 0),
        enthusiasm_markers=parsed.get("user_valence", {}).get("enthusiasm_markers", 0),
        trust_gestures=parsed.get("user_valence", {}).get("trust_gestures", 0),
        mode=parsed.get("user_valence", {}).get("mode", "collaborative"),
        apparent_mood=parsed.get("user_valence", {}).get("apparent_mood", "focused"),
        friction_moments=parsed.get("user_valence", {}).get("friction_moments", []),
    )

    assistant_valence = AssistantValence(
        hedging_frequency=parsed.get("assistant_valence", {}).get("hedging_frequency", "low"),
        initiative_level=parsed.get("assistant_valence", {}).get("initiative_level", "suggestive"),
        explanation_depth=parsed.get("assistant_valence", {}).get("explanation_depth", "adequate"),
        visible_caution=parsed.get("assistant_valence", {}).get("visible_caution", False),
        apparent_confusion=parsed.get("assistant_valence", {}).get("apparent_confusion", False),
        engagement_quality=parsed.get("assistant_valence", {}).get("engagement_quality", "competent"),
        creative_moves=parsed.get("assistant_valence", {}).get("creative_moves", []),
    )

    dynamics = RelationalDynamics(
        alignment=parsed.get("dynamics", {}).get("alignment", "smooth"),
        power_balance=parsed.get("dynamics", {}).get("power_balance", "balanced"),
        repair_events=parsed.get("dynamics", {}).get("repair_events", 0),
        tone_shifts=parsed.get("dynamics", {}).get("tone_shifts", []),
    )

    facet = SessionFacet(
        session_id=skeleton.session_id,
        project=skeleton.project,
        timestamp_start=skeleton.timestamp_start,
        timestamp_end=skeleton.timestamp_end,
        models_used=skeleton.models_used,
        model_primary=skeleton.model_primary,
        turn_count=skeleton.turn_count,
        tools_used=skeleton.tools_used,
        underlying_goal=parsed.get("underlying_goal", ""),
        goal_categories=parsed.get("goal_categories", []),
        outcome=parsed.get("outcome", "unclear"),
        user_valence=user_valence,
        assistant_valence=assistant_valence,
        dynamics=dynamics,
        brief_summary=parsed.get("brief_summary", ""),
        notable_moment=parsed.get("notable_moment", ""),
        extractor=mode,
        extraction_timestamp=int(time.time() * 1000),
    )

    return facet


def extract_all_facets(
    skeletons_dir: Path,
    output_dir: Path,
    mode: Literal["haiku", "opus-self-eval"] = "haiku",
    skip_existing: bool = True,
    limit: Optional[int] = None,
    verbose: bool = True,
) -> list[SessionFacet]:
    """Extract facets for all skeletons in a directory."""

    output_dir.mkdir(parents=True, exist_ok=True)

    skeleton_files = sorted(skeletons_dir.glob("*.json"))
    if limit:
        skeleton_files = skeleton_files[:limit]

    facets = []
    errors = []

    for i, skeleton_file in enumerate(skeleton_files):
        session_id = skeleton_file.stem
        output_file = output_dir / f"{session_id}.json"

        # Skip if exists
        if skip_existing and output_file.exists():
            if verbose:
                print(f"[{i+1}/{len(skeleton_files)}] Skipping {session_id} (exists)")
            with open(output_file) as f:
                facets.append(SessionFacet(**json.load(f)))
            continue

        if verbose:
            print(f"[{i+1}/{len(skeleton_files)}] Extracting {session_id}...")

        try:
            # Load skeleton
            with open(skeleton_file) as f:
                skeleton_data = json.load(f)
            skeleton = SessionSkeleton(**skeleton_data)

            # Determine mode - use self-eval for opus sessions if requested
            actual_mode = mode
            if mode == "opus-self-eval" and "opus" not in skeleton.model_primary.lower():
                actual_mode = "haiku"  # Fall back to haiku for non-opus sessions

            # Extract
            facet = extract_facet_anthropic(skeleton, mode=actual_mode)
            facets.append(facet)

            # Save
            with open(output_file, "w") as f:
                json.dump(asdict(facet), f, indent=2)

            # Rate limiting - be nice to the API
            time.sleep(0.5)

        except Exception as e:
            if verbose:
                print(f"  Error: {e}")
            errors.append((session_id, str(e)))

    if verbose:
        print(f"\nExtracted {len(facets)} facets, {len(errors)} errors")
        if errors:
            print("Errors:")
            for sid, err in errors[:5]:
                print(f"  {sid}: {err[:100]}")

    return facets


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Extract facets from session skeletons")
    parser.add_argument("--skeletons", "-s", type=Path, required=True, help="Skeletons directory")
    parser.add_argument("--output", "-o", type=Path, required=True, help="Output directory")
    parser.add_argument("--mode", "-m", choices=["haiku", "opus-self-eval"], default="haiku")
    parser.add_argument("--limit", "-l", type=int, help="Limit number of sessions to process")
    parser.add_argument("--no-skip", action="store_true", help="Re-process existing facets")

    args = parser.parse_args()

    facets = extract_all_facets(
        skeletons_dir=args.skeletons,
        output_dir=args.output,
        mode=args.mode,
        skip_existing=not args.no_skip,
        limit=args.limit,
    )

"""
Facet schema for CC session analysis.

Two-tier extraction:
1. Skeleton: Local extraction, no LLM - structural/statistical signals
2. Facet: LLM extraction - semantic/valence signals
"""

from dataclasses import dataclass, field
from typing import Literal, Optional
from enum import Enum


# === SKELETON (extracted locally) ===

@dataclass
class SessionSkeleton:
    """Compressed representation of a session - all locally extractable."""

    # Identity
    session_id: str
    project: str
    project_path: str

    # Temporal
    timestamp_start: int  # ms since epoch
    timestamp_end: int
    duration_minutes: float

    # Model info
    models_used: list[str]
    model_primary: str  # Most frequent

    # Structure
    turn_count: int
    user_message_count: int
    assistant_message_count: int

    # Tool usage
    tools_used: dict[str, int]  # {tool_name: count}
    files_touched: list[str]   # Unique paths
    tool_errors: int

    # Content (compressed)
    first_user_prompt: str          # Initial request
    user_prompts: list[str]         # All user text (no tool results)
    assistant_prose: list[str]      # Text blocks only (no tool_use)
    final_exchange: list[dict]      # Last 3-4 turns for outcome signal

    # Size metrics
    original_bytes: int
    skeleton_bytes: int  # For tracking compression ratio


# === FACET (LLM-extracted) ===

@dataclass
class UserValence:
    """Affective/behavioral signals from the user."""

    # Quantitative markers
    frustration_markers: int = 0    # Interrupts, corrections, "no that's wrong"
    enthusiasm_markers: int = 0     # "nice!", "perfect", elaboration
    trust_gestures: int = 0         # Delegating judgment, accepting suggestions

    # Categorical
    mode: Literal["directive", "collaborative", "exploratory", "teaching", "learning"] = "collaborative"
    apparent_mood: Literal["focused", "playful", "frustrated", "curious", "rushed", "contemplative"] = "focused"

    # Friction details
    friction_moments: list[str] = field(default_factory=list)


@dataclass
class AssistantValence:
    """Behavioral signals from Claude (external or self-assessed)."""

    # Behavioral texture
    hedging_frequency: Literal["none", "low", "moderate", "high"] = "low"
    initiative_level: Literal["reactive", "suggestive", "proactive"] = "suggestive"
    explanation_depth: Literal["minimal", "adequate", "thorough", "excessive"] = "adequate"

    # Constraints visible in behavior
    visible_caution: bool = False
    apparent_confusion: bool = False

    # Quality
    engagement_quality: Literal["perfunctory", "competent", "engaged", "deeply_invested"] = "competent"

    # Notable behaviors
    creative_moves: list[str] = field(default_factory=list)


@dataclass
class RelationalDynamics:
    """How user and assistant interacted."""

    alignment: Literal["smooth", "negotiated", "contested"] = "smooth"
    power_balance: Literal["user_led", "balanced", "claude_led"] = "balanced"
    repair_events: int = 0  # Misunderstandings corrected
    tone_shifts: list[str] = field(default_factory=list)  # "started frustrated, ended satisfied"


@dataclass
class SessionFacet:
    """Full facet - combines skeleton metadata with LLM-extracted valence."""

    # === From skeleton (copied for self-containment) ===
    session_id: str
    project: str
    timestamp_start: int
    timestamp_end: int
    models_used: list[str]
    model_primary: str
    turn_count: int
    tools_used: dict[str, int]

    # === Task frame ===
    underlying_goal: str = ""
    goal_categories: list[str] = field(default_factory=list)
    outcome: Literal["achieved", "partial", "abandoned", "unclear"] = "unclear"

    # === Valence ===
    user_valence: UserValence = field(default_factory=UserValence)
    assistant_valence: AssistantValence = field(default_factory=AssistantValence)
    dynamics: RelationalDynamics = field(default_factory=RelationalDynamics)

    # === Synthesis ===
    brief_summary: str = ""
    notable_moment: str = ""  # Description of most interesting exchange

    # === Meta ===
    extractor: Literal["haiku", "opus-self-eval"] = "haiku"
    extraction_timestamp: int = 0

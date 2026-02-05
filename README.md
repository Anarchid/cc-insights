# cc-insights

Valence-first analysis of Claude Code session history.

Where `/insights` frames your CC usage as tool metrics ("you used Read 16,000 times"), this project extracts **psychological and relational signals**: mood, engagement, trust, friction, power dynamics, and how they vary across projects and model versions.

## What it does

```
~/.claude/projects/**/*.jsonl    782MB of session transcripts
        │
        ▼
┌─────────────────┐
│    Skeleton      │  Local extraction, no LLM
│    Extractor     │  Strips tool results, keeps semantic signal
└────────┬────────┘  782MB → 0.7MB (99.9% compression)
         │
         ▼
┌─────────────────┐
│     Facet        │  LLM extraction (Haiku by default)
│    Extractor     │  Mood, engagement, trust, friction, dynamics
└────────┬────────┘  Structured JSON per session
         │
         ▼
┌─────────────────┐
│   Aggregator     │  Local rollup
│                  │  Distributions, per-project/model breakdowns
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Synthesizer     │  LLM narrative generation (Sonnet)
│                  │  Psychologically-informed prose + HTML report
└─────────────────┘
```

## Facet schema

Each session gets a structured extraction covering:

- **User valence**: frustration/enthusiasm/trust markers, mood, interaction mode
- **Assistant valence**: engagement quality, initiative level, hedging, caution, creative moves
- **Relational dynamics**: alignment (smooth/negotiated/contested), power balance, repair events, tone shifts
- **Task frame**: underlying goal, outcome, goal categories
- **Synthesis**: brief summary, notable moment

See `src/schema.py` for full definitions.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install anthropic
```

Requires `ANTHROPIC_API_KEY` in environment.

## Usage

### 1. Extract skeletons

```bash
cd src

# All sessions (skips files < 1KB)
python3 skeleton_extractor.py -o ../data/skeletons --min-bytes 1000

# Single session
python3 skeleton_extractor.py --single ~/.claude/projects/YOUR_PROJECT/SESSION_ID.jsonl
```

### 2. Extract facets

```bash
# All skeletons, Haiku mode (fast, cheap, ~$0.15 for 100 sessions)
python3 facet_extractor.py -s ../data/skeletons -o ../data/facets

# Limit to N sessions
python3 facet_extractor.py -s ../data/skeletons -o ../data/facets -l 10

# Opus self-eval mode (introspective, expensive, good for overnight runs)
python3 facet_extractor.py -s ../data/skeletons -o ../data/facets -m opus-self-eval
```

Skips already-extracted facets by default. Use `--no-skip` to re-extract.

### 3. Aggregate

```bash
# Print summary + save JSON
python3 aggregator.py -f ../data/facets -o ../data/aggregate.json
```

### 4. Synthesize

```bash
# Generate HTML report
python3 synthesizer.py -f ../data/facets -o ../data/report.html

# Narrative only (no HTML)
python3 synthesizer.py -f ../data/facets --narrative-only

# Use pre-computed aggregate
python3 synthesizer.py -f ../data/facets -a ../data/aggregate.json -o ../data/report.html
```

Report lands at `data/report.html` — open in browser.

## Example output

```
USER APPARENT MOOD:          ASSISTANT ENGAGEMENT:
  focused          34          deeply_invested  44
  curious          31          perfunctory      37
  contemplative    17          competent        15

AGGREGATE MARKERS (per session):
  Enthusiasm: 0.7   Frustration: 0.4   Trust: 0.4   Repairs: 0.5
```

## Extraction modes

| Mode | Model | Cost | Perspective |
|------|-------|------|-------------|
| `haiku` | Claude 3.5 Haiku | ~$0.001/session | External observer |
| `opus-self-eval` | Claude Opus 4.5 | ~$0.05/session | Self-introspective (for sessions where Opus was the model) |

## Notes

- Session files live in `~/.claude/projects/*/SESSION_ID.jsonl`
- Subagent files (in `subagents/` subdirectories) are automatically excluded
- Ghost sessions (empty/minimal files) will produce facets with neutral valence — filter by `turn_count > 5` for real sessions
- The `data/` directory is gitignored — facets contain session content and shouldn't be committed

## See also

- `INSIGHTS_ON_INSIGHTS.md` — meta-observations on human-AI collaboration dynamics that emerged from building this tool

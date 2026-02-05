"""
Skeleton extractor - compresses session JSONL files to semantic essentials.

No LLM calls. Pure local processing.
"""

import json
import os
from pathlib import Path
from collections import Counter
from dataclasses import asdict
from typing import Iterator, Optional

from schema import SessionSkeleton


CLAUDE_DIR = Path.home() / ".claude"
PROJECTS_DIR = CLAUDE_DIR / "projects"


def iter_session_files(
    min_bytes: int = 0,
    max_bytes: Optional[int] = None,
    project_filter: Optional[str] = None,
) -> Iterator[Path]:
    """Yield session JSONL files matching criteria."""
    for session_file in PROJECTS_DIR.glob("*/*.jsonl"):
        # Skip subagent files
        if "/subagents/" in str(session_file):
            continue

        size = session_file.stat().st_size
        if size < min_bytes:
            continue
        if max_bytes and size > max_bytes:
            continue

        if project_filter and project_filter not in str(session_file):
            continue

        yield session_file


def extract_text_content(content: list | str) -> str:
    """Extract just the text from a message content array."""
    if isinstance(content, str):
        return content

    texts = []
    for block in content:
        if isinstance(block, dict):
            if block.get("type") == "text":
                texts.append(block.get("text", ""))
            # Skip tool_use, tool_result, images, etc.
        elif isinstance(block, str):
            texts.append(block)

    return "\n".join(texts)


def extract_tool_calls(content: list) -> list[dict]:
    """Extract tool use blocks from content."""
    if not isinstance(content, list):
        return []

    tools = []
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            tools.append({
                "name": block.get("name", "unknown"),
                "input": block.get("input", {}),
            })
    return tools


def extract_skeleton(session_path: Path, max_prompt_chars: int = 2000) -> SessionSkeleton:
    """Extract a skeleton from a session JSONL file."""

    session_id = session_path.stem
    project_path = session_path.parent.name
    # Convert path encoding back to readable form
    project = project_path.replace("-home-annarhiid-", "~/").replace("-", "/")

    original_bytes = session_path.stat().st_size

    messages = []
    with open(session_path) as f:
        for line in f:
            try:
                messages.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    # Filter to actual conversation messages
    user_msgs = []
    assistant_msgs = []
    timestamps = []
    models = []
    tool_usage = Counter()
    files_touched = set()
    tool_errors = 0

    for msg in messages:
        msg_type = msg.get("type", "")
        ts = msg.get("timestamp")
        if ts:
            # Ensure timestamp is numeric
            if isinstance(ts, str):
                try:
                    ts = int(ts)
                except ValueError:
                    ts = None
            if ts:
                timestamps.append(ts)

        if msg_type == "user":
            inner = msg.get("message", {})
            content = inner.get("content", [])
            text = extract_text_content(content)

            # Check if this is a tool_result (don't include full content)
            has_tool_result = False
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        has_tool_result = True
                        # Check for errors
                        if block.get("is_error"):
                            tool_errors += 1
                        break

            if not has_tool_result and text.strip():
                user_msgs.append({
                    "text": text[:max_prompt_chars],
                    "timestamp": ts,
                    "full_text": text,
                })

        elif msg_type == "assistant":
            inner = msg.get("message", {})
            model = inner.get("model", "")
            if model:
                models.append(model)

            content = inner.get("content", [])
            text = extract_text_content(content)
            tools = extract_tool_calls(content)

            for tool in tools:
                tool_usage[tool["name"]] += 1
                # Extract file paths from common tools
                inp = tool.get("input", {})
                if "file_path" in inp:
                    files_touched.add(inp["file_path"])
                elif "path" in inp:
                    files_touched.add(inp["path"])
                elif "command" in inp:
                    # Could parse commands for paths, but skip for now
                    pass

            if text.strip():
                assistant_msgs.append({
                    "text": text[:max_prompt_chars],
                    "timestamp": ts,
                    "tool_count": len(tools),
                })

    # Compute temporal bounds
    if timestamps:
        ts_start = min(timestamps)
        ts_end = max(timestamps)
        duration_min = (ts_end - ts_start) / 1000 / 60
    else:
        ts_start = ts_end = 0
        duration_min = 0

    # Primary model (most frequent)
    model_counts = Counter(models)
    model_primary = model_counts.most_common(1)[0][0] if model_counts else "unknown"

    # Build final exchange (last few turns)
    all_turns = []
    for um in user_msgs:
        all_turns.append({"role": "user", "text": um["text"], "ts": um.get("timestamp", 0)})
    for am in assistant_msgs:
        all_turns.append({"role": "assistant", "text": am["text"], "ts": am.get("timestamp", 0)})
    all_turns.sort(key=lambda x: x.get("ts") or 0)
    final_exchange = all_turns[-4:] if len(all_turns) >= 4 else all_turns

    skeleton = SessionSkeleton(
        session_id=session_id,
        project=project,
        project_path=project_path,
        timestamp_start=ts_start,
        timestamp_end=ts_end,
        duration_minutes=round(duration_min, 1),
        models_used=list(set(models)),
        model_primary=model_primary,
        turn_count=len(user_msgs) + len(assistant_msgs),
        user_message_count=len(user_msgs),
        assistant_message_count=len(assistant_msgs),
        tools_used=dict(tool_usage),
        files_touched=sorted(files_touched)[:50],  # Cap at 50
        tool_errors=tool_errors,
        first_user_prompt=user_msgs[0]["full_text"][:3000] if user_msgs else "",
        user_prompts=[m["text"] for m in user_msgs[:20]],  # Cap at 20
        assistant_prose=[m["text"] for m in assistant_msgs[:20]],
        final_exchange=final_exchange,
        original_bytes=original_bytes,
        skeleton_bytes=0,  # Filled after serialization
    )

    # Calculate skeleton size
    skeleton.skeleton_bytes = len(json.dumps(asdict(skeleton)))

    return skeleton


def extract_all_skeletons(
    output_dir: Optional[Path] = None,
    min_bytes: int = 0,
    max_bytes: Optional[int] = None,
    verbose: bool = True,
) -> list[SessionSkeleton]:
    """Extract skeletons from all matching sessions."""

    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    skeletons = []
    session_files = list(iter_session_files(min_bytes=min_bytes, max_bytes=max_bytes))

    for i, session_path in enumerate(session_files):
        if verbose and i % 20 == 0:
            print(f"Processing {i}/{len(session_files)}...")

        try:
            skeleton = extract_skeleton(session_path)
            skeletons.append(skeleton)

            if output_dir:
                out_file = output_dir / f"{skeleton.session_id}.json"
                with open(out_file, "w") as f:
                    json.dump(asdict(skeleton), f, indent=2)

        except Exception as e:
            if verbose:
                print(f"Error processing {session_path}: {e}")

    if verbose:
        total_original = sum(s.original_bytes for s in skeletons)
        total_skeleton = sum(s.skeleton_bytes for s in skeletons)
        ratio = total_skeleton / total_original if total_original else 0
        print(f"\nExtracted {len(skeletons)} skeletons")
        print(f"Compression: {total_original/1024/1024:.1f}MB -> {total_skeleton/1024/1024:.1f}MB ({ratio:.1%})")

    return skeletons


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Extract skeletons from CC sessions")
    parser.add_argument("--output", "-o", type=Path, help="Output directory for skeleton JSON files")
    parser.add_argument("--min-bytes", type=int, default=0, help="Minimum session file size")
    parser.add_argument("--max-bytes", type=int, help="Maximum session file size")
    parser.add_argument("--single", type=Path, help="Process a single session file")

    args = parser.parse_args()

    if args.single:
        skeleton = extract_skeleton(args.single)
        print(json.dumps(asdict(skeleton), indent=2))
    else:
        skeletons = extract_all_skeletons(
            output_dir=args.output,
            min_bytes=args.min_bytes,
            max_bytes=args.max_bytes,
        )

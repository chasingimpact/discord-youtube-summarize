from dataclasses import dataclass
from typing import List

import anthropic

from config import ANTHROPIC_API_KEY, MAX_SUMMARY_LENGTH


@dataclass
class Summary:
    summary: str
    key_points: str  # Raw string for backward compatibility
    key_points_list: List[str]  # Parsed list for rendering
    tone: str  # e.g., "educational", "conversational", "technical"


SYSTEM_PROMPT = """You are a sharp, efficient content analyst with deep domain knowledge. Extract the core value from video transcripts.

Your style:
- Concise and direct - no filler words
- Every sentence must add value
- Write like a senior editor at a top publication
- Capture the essence, not the fluff
- Enrich with relevant context from your knowledge when it adds value"""

USER_PROMPT_TEMPLATE = """Analyze this transcript and extract the essential content:

{transcript}

Respond in this EXACT format:

SUMMARY:
[3-4 punchy sentences. DO NOT restate the video title - assume the reader already sees it. Jump straight into the insight, the "why it matters", and supporting context. Enrich with relevant data, statistics, or background from your knowledge that adds depth. Be direct, specific, and informative.]

HEADLINES:
1. [Headline 1]: [1-2 sentences of supporting detail with specific examples or data when available]
2. [Headline 2]: [1-2 sentences of supporting detail with specific examples or data when available]
3. [Headline 3]: [1-2 sentences of supporting detail with specific examples or data when available]
4. [Headline 4]: [1-2 sentences of supporting detail with specific examples or data when available]

TONE:
[Single word: educational, conversational, technical, inspirational, analytical, casual, formal, humorous, or similar]

Rules:
- Summary should be 300-400 characters - pack in value
- NEVER start summary by restating the title or topic - dive into the substance
- Add relevant context, statistics, or background from your knowledge to enrich the summary
- Headlines should be 3-6 words each, compelling and specific
- Each detail should be 1-2 sentences with concrete specifics, numbers, or examples
- Pick the 4 most important/interesting points, not just the first 4 mentioned
- No generic headlines like "Key Information" - be specific
- PLAIN TEXT ONLY - no markdown, no asterisks, no formatting"""


def parse_key_points(key_points_str: str) -> List[str]:
    """Parse headlines string into a list of 'Headline: Detail' strings."""
    points = []
    for line in key_points_str.split('\n'):
        line = line.strip()
        # Remove numbering like "1. " or "1) "
        if line and line[0].isdigit():
            line = line.lstrip('0123456789.)- ').strip()
        if line:
            points.append(line)
    return points


def summarize_transcript(transcript: str) -> Summary:
    """
    Generate a concise summary and 4 headlines from a transcript.
    """
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # Truncate very long transcripts
    max_transcript_chars = 50000
    if len(transcript) > max_transcript_chars:
        transcript = transcript[:max_transcript_chars] + "... [truncated]"

    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=800,
        system=SYSTEM_PROMPT,
        messages=[
            {"role": "user", "content": USER_PROMPT_TEMPLATE.format(transcript=transcript)}
        ]
    )

    response_text = message.content[0].text

    # Parse the response
    summary = ""
    key_points = ""
    tone = "informative"

    if "SUMMARY:" in response_text and "HEADLINES:" in response_text:
        parts = response_text.split("HEADLINES:")
        summary_part = parts[0].replace("SUMMARY:", "").strip()
        headlines_and_tone = parts[1].strip() if len(parts) > 1 else ""

        # Extract tone if present
        if "TONE:" in headlines_and_tone:
            tone_parts = headlines_and_tone.split("TONE:")
            key_points = tone_parts[0].strip()
            tone = tone_parts[1].strip().split()[0].lower() if tone_parts[1].strip() else "informative"
        else:
            key_points = headlines_and_tone

        summary = summary_part
    else:
        summary = response_text[:MAX_SUMMARY_LENGTH]
        key_points = ""

    key_points_list = parse_key_points(key_points)

    return Summary(summary=summary, key_points=key_points, key_points_list=key_points_list, tone=tone)

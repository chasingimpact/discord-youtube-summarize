from config import (
    WHISPER_COST_PER_MINUTE,
    ANTHROPIC_INPUT_COST_PER_1K_TOKENS,
    ANTHROPIC_OUTPUT_COST_PER_1K_TOKENS,
)

# Average words per minute in speech
WORDS_PER_MINUTE = 150
# Average tokens per word (rough estimate)
TOKENS_PER_WORD = 1.3
# Expected output tokens for summary
EXPECTED_OUTPUT_TOKENS = 300


def estimate_cost(duration_seconds: int) -> dict:
    """
    Estimate the cost to process a video of given duration.

    Returns a dict with breakdown and total cost.
    """
    duration_minutes = duration_seconds / 60

    # Whisper transcription cost
    whisper_cost = duration_minutes * WHISPER_COST_PER_MINUTE

    # Estimate transcript length
    estimated_words = duration_minutes * WORDS_PER_MINUTE
    estimated_input_tokens = estimated_words * TOKENS_PER_WORD

    # Anthropic costs
    anthropic_input_cost = (estimated_input_tokens / 1000) * ANTHROPIC_INPUT_COST_PER_1K_TOKENS
    anthropic_output_cost = (EXPECTED_OUTPUT_TOKENS / 1000) * ANTHROPIC_OUTPUT_COST_PER_1K_TOKENS
    anthropic_total = anthropic_input_cost + anthropic_output_cost

    total_cost = whisper_cost + anthropic_total

    return {
        "duration_minutes": round(duration_minutes, 1),
        "whisper_cost": round(whisper_cost, 4),
        "anthropic_input_cost": round(anthropic_input_cost, 4),
        "anthropic_output_cost": round(anthropic_output_cost, 4),
        "anthropic_total": round(anthropic_total, 4),
        "total_cost": round(total_cost, 4),
    }


def format_cost_estimate(duration_seconds: int) -> str:
    """Format cost estimate as a readable string."""
    estimate = estimate_cost(duration_seconds)
    return (
        f"**Estimated Cost for {estimate['duration_minutes']} min video:**\n"
        f"- Whisper transcription: ${estimate['whisper_cost']:.3f}\n"
        f"- Claude summarization: ${estimate['anthropic_total']:.3f}\n"
        f"- **Total: ${estimate['total_cost']:.3f}**"
    )

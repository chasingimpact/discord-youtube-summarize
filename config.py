import os
from dotenv import load_dotenv

load_dotenv()

# API Keys
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

# Whitelisted user IDs (comma-separated in env)
_whitelist_str = os.getenv("WHITELISTED_USER_IDS", "")
WHITELISTED_USER_IDS = set(
    int(uid.strip()) for uid in _whitelist_str.split(",") if uid.strip()
)

# Constants
MAX_DOWNLOAD_DURATION_SECONDS = 60 * 60  # 60 minutes max download
DEFAULT_SEGMENT_DURATION_SECONDS = 20 * 60  # 20 minutes default segment
MAX_SUMMARY_LENGTH = 1500  # Characters, to fit in Discord message
COMMAND_PREFIX = "!ytldr"
AUDIO_BITRATE = "64k"  # Lower bitrate for faster processing, still good for Whisper

# Database
DATABASE_PATH = os.path.join(os.path.dirname(__file__), "videos.db")

# Cost rates (USD)
WHISPER_COST_PER_MINUTE = 0.006
ANTHROPIC_INPUT_COST_PER_1K_TOKENS = 0.003
ANTHROPIC_OUTPUT_COST_PER_1K_TOKENS = 0.015


def validate_config():
    """Validate that all required environment variables are set."""
    missing = []
    if not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")
    if not OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if not DISCORD_TOKEN:
        missing.append("DISCORD_TOKEN")
    if not WHITELISTED_USER_IDS:
        missing.append("WHITELISTED_USER_IDS")

    if missing:
        raise ValueError(f"Missing required environment variables: {', '.join(missing)}")

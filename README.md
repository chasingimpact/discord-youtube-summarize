# ytldr

Discord bot that transcribes YouTube videos and generates visual summaries.

Send `!ytldr <youtube-url>` in Discord. The bot downloads the audio, transcribes it with OpenAI Whisper, summarizes it with Claude, and returns a clean infographic.

## How it works

1. Downloads audio from YouTube (yt-dlp)
2. Transcribes speech to text (OpenAI Whisper API)
3. Generates summary, headlines, and tone analysis (Anthropic Claude)
4. Renders infographic PNG (Playwright + Chromium)
5. Uploads image to Discord

## Quick Start (Docker)

```bash
# Clone the repo
git clone https://github.com/chasingimpact/discord-youtube-summarize.git
cd discord-youtube-summarize

# Copy and edit environment file
cp .env.example .env
# Edit .env with your API keys

# Run with Docker Compose
docker compose up -d
```

## Manual Setup

### Requirements

- Python 3.10+
- ffmpeg
- API keys for OpenAI and Anthropic
- Discord user token

### Installation

```bash
# Create virtual environment
python -m venv venv

# Activate
venv\Scripts\activate      # Windows
source venv/bin/activate   # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Install Playwright browser
playwright install chromium

# Configure environment
cp .env.example .env
```

### Configuration

Create a `.env` file:

```
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
DISCORD_TOKEN=your_discord_user_token
WHITELISTED_USER_IDS=123456789,987654321
```

- `DISCORD_TOKEN`: Your Discord user token (not a bot token)
- `WHITELISTED_USER_IDS`: Comma-separated Discord user IDs that can use the bot

### Run

```bash
python bot.py
```

## Usage

In any Discord channel:

```
!ytldr https://youtube.com/watch?v=dQw4w9WgXcQ
```

### Examples

```
!ytldr https://youtu.be/abc123             # Summarize first 20 minutes
!ytldr https://youtu.be/abc123 20-40       # Summarize minutes 20-40
!ytldr https://youtu.be/abc123 40-60       # Summarize minutes 40-60
!ytldr https://youtu.be/abc123 full        # Summarize entire video (max 60 min)
```

### Output

The bot generates an infographic with:
- Video thumbnail and title
- Duration, word count, and content tone
- AI-generated summary
- 4 key headlines with details
- Processing stats

Results are cached - subsequent requests for the same video segment return instantly.

## Limits

- Maximum video length: 60 minutes
- Default segment: first 20 minutes
- Cached results never expire

## Cost

Per 20-minute segment:
- Whisper transcription: ~$0.12
- Claude summarization: ~$0.02
- Total: ~$0.14

## Project Structure

```
bot.py              - Discord bot and command handling
config.py           - Environment variables and constants
transcriber.py      - YouTube download + Whisper transcription
summarizer.py       - Claude summarization and tone analysis
database.py         - SQLite cache
cost_estimator.py   - Cost calculation
renderer/
  slide_generator.py    - Playwright PNG rendering
  templates/
    infographic.html    - Infographic template
```

## Docker

Build and run manually:

```bash
docker build -t ytldr .
docker run -d --env-file .env ytldr
```

Or use Docker Compose:

```bash
docker compose up -d      # Start
docker compose logs -f    # View logs
docker compose down       # Stop
```

## License

MIT

## Disclaimer

This is a Discord self-bot, which violates Discord's Terms of Service. Use at your own risk. Your account may be banned.

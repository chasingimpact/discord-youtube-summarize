import asyncio
import io
import re
import time
import discord

from config import (
    DISCORD_TOKEN,
    WHITELISTED_USER_IDS,
    COMMAND_PREFIX,
    validate_config,
)
from database import get_cached_video, save_video
from transcriber import (
    transcribe_video_with_progress,
    VideoDurationError,
    TranscriptionError,
    get_video_info,
    get_available_segments,
)
from summarizer import summarize_transcript, Summary
from cost_estimator import estimate_cost
from renderer.slide_generator import generate_infographic


# Validate configuration on startup
validate_config()

client = discord.Client()


def is_youtube_url(url: str) -> bool:
    """Check if a URL is a valid YouTube URL."""
    youtube_patterns = [
        r'(https?://)?(www\.)?youtube\.com/watch\?v=',
        r'(https?://)?(www\.)?youtu\.be/',
        r'(https?://)?(www\.)?youtube\.com/embed/',
    ]
    return any(re.match(pattern, url) for pattern in youtube_patterns)


def normalize_youtube_url(url: str) -> str:
    """Normalize YouTube URL to standard format for caching."""
    patterns = [
        r'(?:v=|/v/|youtu\.be/|/embed/)([a-zA-Z0-9_-]{11})',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            video_id = match.group(1)
            return f"https://www.youtube.com/watch?v={video_id}"
    return url


def extract_video_id(url: str) -> str:
    """Extract video ID from YouTube URL."""
    patterns = [
        r'(?:v=|/v/|youtu\.be/|/embed/)([a-zA-Z0-9_-]{11})',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return ""


def format_progress(title: str, step: str, percent: int, details: str = "") -> str:
    """Format progress message with visual bar."""
    # ASCII gun shooting bullet toward target
    track_length = 20
    bullet_pos = int(track_length * percent / 100)

    # Build the track with bullet
    track = [" "] * track_length
    if bullet_pos < track_length:
        track[bullet_pos] = "*"

    track_str = "".join(track)
    target = "(X)" if percent >= 100 else "(@)"

    # Multi-line ASCII gun
    gun = f"""```
      ___
  ___|   |==>{track_str}{target}
 |___|___|
```"""

    msg = f"**{title}**\n"
    msg += gun + "\n"
    msg += f"**{step}** - {percent}%"
    if details:
        msg += f"\n{details}"
    return msg


def format_text_response(title: str, summary: Summary, segment_start: int, segment_end: int,
                         processing_time: float, estimated_cost: float) -> str:
    """Format the final summary as text (fallback if GIF fails)."""
    segment_info = f"[{segment_start // 60}-{segment_end // 60} min]"

    response = f"**{title}** {segment_info}\n\n"
    response += f"**Summary:**\n{summary.summary}\n\n"

    if summary.key_points:
        response += f"**Key Points:**\n{summary.key_points}\n\n"

    response += f"*Completed in {processing_time:.1f}s | Cost: ~${estimated_cost:.3f}*"

    return response


@client.event
async def on_ready():
    print(f"Logged in as {client.user}")
    print(f"Whitelisted users: {WHITELISTED_USER_IDS}")
    print("Ready to process !ytldr commands")


@client.event
async def on_message(message):
    # For self-bots, we process our own messages (we ARE the bot)
    if message.author.id not in WHITELISTED_USER_IDS:
        return

    if not message.content.startswith(COMMAND_PREFIX):
        return

    # Parse command: !ytldr <url> [segment]
    parts = message.content.split()
    if len(parts) < 2:
        await message.reply(
            "**Usage:**\n"
            "`!ytldr <url>` - Summarize first 20 min\n"
            "`!ytldr <url> 20-40` - Summarize minutes 20-40\n"
            "`!ytldr <url> full` - Summarize entire video (up to 60 min)"
        )
        return

    url = parts[1].strip()
    segment = parts[2].strip() if len(parts) > 2 else None

    if not is_youtube_url(url):
        await message.reply("Please provide a valid YouTube URL.")
        return

    normalized_url = normalize_youtube_url(url)
    video_id = extract_video_id(url)
    cache_key = f"{normalized_url}:{segment or 'default'}"

    # Check cache first
    cached = get_cached_video(cache_key)
    if cached:
        summary = Summary(
            summary=cached.summary,
            key_points=cached.key_points,
            key_points_list=cached.key_points.split('\n') if cached.key_points else []
        )
        response = format_text_response(
            title=cached.title,
            summary=summary,
            segment_start=cached.segment_start,
            segment_end=cached.segment_end,
            processing_time=0,
            estimated_cost=0,
        )
        await message.reply(f"**(Cached)**\n{response}")
        return

    # Send initial status message
    status_msg = await message.channel.send(
        format_progress("Initializing...", "Fetching video info...", 0)
    )

    start_time = time.time()

    try:
        # Get video info
        info = get_video_info(normalized_url)
        title = info['title']
        duration_min = info['duration'] // 60

        # Show segment info for long videos
        segment_note = ""
        if duration_min > 20 and segment is None:
            segments = get_available_segments(info['duration'])
            if len(segments) > 1:
                segment_note = f"\n*Other segments: {', '.join(segments[1:])}*"

        await status_msg.edit(content=format_progress(
            title, "Downloading audio...", 5,
            f"Video length: {duration_min} min{segment_note}"
        ))

        # Progress callback
        last_update = [0]

        async def update_progress(step: str, percent: int, details: str = ""):
            now = time.time()
            if now - last_update[0] >= 1.0:
                last_update[0] = now
                try:
                    await status_msg.edit(content=format_progress(title, step, percent, details))
                except:
                    pass

        # Run transcription
        loop = asyncio.get_event_loop()

        await update_progress("Downloading audio...", 10, f"Video length: {duration_min} min")

        video_info = await loop.run_in_executor(
            None,
            lambda: transcribe_video_with_progress(
                normalized_url,
                segment,
                lambda step, pct, details="": asyncio.run_coroutine_threadsafe(
                    update_progress(step, pct, details), loop
                )
            )
        )

        # Summarization phase
        await update_progress("Generating summary with Claude...", 85)

        summary = await loop.run_in_executor(
            None,
            lambda: summarize_transcript(video_info.transcript)
        )

        # Calculate cost
        segment_duration = video_info.segment_end - video_info.segment_start
        cost = estimate_cost(segment_duration)
        processing_time = time.time() - start_time

        # Save to cache
        save_video(
            url=cache_key,
            video_id=video_info.video_id,
            title=video_info.title,
            description=video_info.description,
            duration_seconds=video_info.duration_seconds,
            transcript=video_info.transcript,
            summary=summary.summary,
            key_points=summary.key_points,
            segment_start=video_info.segment_start,
            segment_end=video_info.segment_end,
        )

        # Generate infographic image
        await update_progress("Generating infographic...", 92)

        try:
            # Prepare summary data for renderer
            thumbnail_url = f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"
            segment_start_min = video_info.segment_start // 60
            segment_end_min = video_info.segment_end // 60
            segment_label = f"{segment_start_min}-{segment_end_min} min"

            # Calculate word count and processing speed
            word_count = len(video_info.transcript.split())
            words_per_second = word_count / processing_time if processing_time > 0 else 0

            summary_data = {
                'title': video_info.title,
                'video_id': video_id,
                'duration_min': segment_duration // 60,
                'segment_label': segment_label,
                'summary': summary.summary,
                'key_points': summary.key_points_list,
                'processing_time': f"{processing_time:.0f}",
                'cost': f"{cost['total_cost']:.2f}",
                'thumbnail_url': thumbnail_url,
                'word_count': f"{word_count:,}",
                'tone': summary.tone,
                'speed': f"{words_per_second:.0f} words/sec",
            }

            # Generate infographic PNG
            png_bytes = await generate_infographic(summary_data)

            await update_progress("Uploading...", 98)

            # Upload PNG
            image_file = discord.File(
                io.BytesIO(png_bytes),
                filename=f"ytldr_{video_id}.png"
            )

            # Delete status message and send image
            await status_msg.delete()
            await message.reply(file=image_file)

        except Exception as render_error:
            # Fallback to text if image generation fails
            print(f"Image generation failed: {render_error}")
            response = format_text_response(
                title=video_info.title,
                summary=summary,
                segment_start=video_info.segment_start,
                segment_end=video_info.segment_end,
                processing_time=processing_time,
                estimated_cost=cost['total_cost'],
            )
            await status_msg.edit(content=response)

    except VideoDurationError as e:
        await status_msg.edit(content=f"**Error:** {str(e)}")
    except TranscriptionError as e:
        await status_msg.edit(content=f"**Transcription failed:** {str(e)}")
    except Exception as e:
        await status_msg.edit(content=f"**Error:** {str(e)}")


if __name__ == "__main__":
    print("Starting YouTube Transcribe Bot...")
    client.run(DISCORD_TOKEN)

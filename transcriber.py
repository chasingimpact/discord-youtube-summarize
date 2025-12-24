import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Optional, Tuple, Callable

import yt_dlp
from openai import OpenAI

from config import (
    OPENAI_API_KEY,
    MAX_DOWNLOAD_DURATION_SECONDS,
    DEFAULT_SEGMENT_DURATION_SECONDS,
    AUDIO_BITRATE,
)


@dataclass
class VideoInfo:
    video_id: str
    title: str
    description: str
    duration_seconds: int
    transcript: str
    segment_start: int  # Start time in seconds
    segment_end: int    # End time in seconds


class TranscriptionError(Exception):
    """Raised when transcription fails."""
    pass


class VideoDurationError(Exception):
    """Raised when video exceeds maximum duration."""
    pass


def extract_video_id(url: str) -> Optional[str]:
    """Extract YouTube video ID from URL."""
    patterns = [
        r'(?:v=|/v/|youtu\.be/|/embed/)([a-zA-Z0-9_-]{11})',
        r'^([a-zA-Z0-9_-]{11})$',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


def get_video_info(url: str) -> dict:
    """Get video metadata without downloading."""
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': False,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        return {
            'video_id': info.get('id', ''),
            'title': info.get('title', 'Unknown Title'),
            'description': info.get('description', '')[:500],
            'duration': info.get('duration', 0),
        }


def download_audio(url: str, output_path: str) -> str:
    """Download audio from YouTube video at lower bitrate for faster processing."""
    ydl_opts = {
        'format': 'bestaudio/best',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': AUDIO_BITRATE.replace('k', ''),  # e.g., "64"
        }],
        'outtmpl': output_path,
        'quiet': True,
        'no_warnings': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])
    return output_path + '.mp3'


def trim_audio(input_path: str, output_path: str, start_seconds: int, end_seconds: int) -> str:
    """Trim audio file to specified time range using ffmpeg."""
    duration = end_seconds - start_seconds
    cmd = [
        'ffmpeg', '-y',
        '-i', input_path,
        '-ss', str(start_seconds),
        '-t', str(duration),
        '-acodec', 'libmp3lame',
        '-ab', AUDIO_BITRATE,
        output_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise TranscriptionError(f"Failed to trim audio: {result.stderr}")
    return output_path


def transcribe_audio(audio_path: str) -> str:
    """Transcribe audio file using OpenAI Whisper API."""
    client = OpenAI(api_key=OPENAI_API_KEY)

    with open(audio_path, 'rb') as audio_file:
        transcript = client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
            response_format="text"
        )

    return transcript


def parse_segment(segment_str: Optional[str], video_duration: int) -> Tuple[int, int]:
    """
    Parse segment string like '0-20', '20-40', 'full' into start/end seconds.

    Returns (start_seconds, end_seconds)
    """
    if not segment_str or segment_str.lower() == 'default':
        # Default: first 20 minutes or full video if shorter
        end = min(DEFAULT_SEGMENT_DURATION_SECONDS, video_duration)
        return (0, end)

    if segment_str.lower() == 'full':
        return (0, video_duration)

    # Parse "X-Y" format (in minutes)
    match = re.match(r'(\d+)-(\d+)', segment_str)
    if match:
        start_min = int(match.group(1))
        end_min = int(match.group(2))
        start_sec = start_min * 60
        end_sec = min(end_min * 60, video_duration)
        return (start_sec, end_sec)

    raise ValueError(f"Invalid segment format: {segment_str}. Use '0-20', '20-40', or 'full'")


def get_available_segments(video_duration: int) -> list:
    """Get list of available 20-minute segments for a video."""
    segments = []
    duration_min = video_duration // 60

    for start in range(0, duration_min, 20):
        end = min(start + 20, duration_min)
        if end > start:
            segments.append(f"{start}-{end}")

    return segments


def transcribe_video(url: str, segment: Optional[str] = None) -> VideoInfo:
    """
    Full pipeline: get video info, download audio, optionally trim, transcribe.
    """
    return transcribe_video_with_progress(url, segment, None)


def transcribe_video_with_progress(
    url: str,
    segment: Optional[str] = None,
    progress_callback: Optional[Callable[[str, int, str], None]] = None
) -> VideoInfo:
    """
    Full pipeline with progress reporting.

    Args:
        url: YouTube video URL
        segment: Optional segment string like '0-20', '20-40', 'full', or None for default
        progress_callback: Optional callback(step, percent, details) for progress updates

    Returns VideoInfo with all metadata and transcript.
    """
    def report(step: str, percent: int, details: str = ""):
        if progress_callback:
            try:
                progress_callback(step, percent, details)
            except:
                pass

    # Get video metadata
    info = get_video_info(url)
    video_duration = info['duration']

    # Check max download duration (60 minutes)
    if video_duration > MAX_DOWNLOAD_DURATION_SECONDS:
        max_minutes = MAX_DOWNLOAD_DURATION_SECONDS // 60
        actual_minutes = video_duration // 60
        raise VideoDurationError(
            f"Video is {actual_minutes} minutes long. Maximum allowed is {max_minutes} minutes."
        )

    # Parse segment
    try:
        start_sec, end_sec = parse_segment(segment, video_duration)
    except ValueError as e:
        raise TranscriptionError(str(e))

    segment_duration = (end_sec - start_sec) // 60

    # Download and transcribe
    with tempfile.TemporaryDirectory() as temp_dir:
        output_path = os.path.join(temp_dir, 'audio')
        try:
            # Download phase (10-40%)
            report("Downloading audio...", 15, f"Segment: {start_sec//60}-{end_sec//60} min")

            # Use progress hook for download
            def download_hook(d):
                if d['status'] == 'downloading':
                    try:
                        percent_str = d.get('_percent_str', '0%').strip().replace('%', '')
                        dl_percent = float(percent_str)
                        # Map download progress to 15-35%
                        mapped_percent = int(15 + (dl_percent * 0.2))
                        report("Downloading audio...", mapped_percent, f"{d.get('_percent_str', '')} - {d.get('_speed_str', '')}")
                    except:
                        pass
                elif d['status'] == 'finished':
                    report("Converting to MP3...", 38)

            ydl_opts = {
                'format': 'bestaudio/best',
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': AUDIO_BITRATE.replace('k', ''),
                }],
                'outtmpl': output_path,
                'quiet': True,
                'no_warnings': True,
                'progress_hooks': [download_hook],
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

            audio_path = output_path + '.mp3'

            # Trim phase (40-50%)
            if start_sec > 0 or end_sec < video_duration:
                report("Trimming audio...", 42, f"Extracting {segment_duration} min segment")
                trimmed_path = os.path.join(temp_dir, 'trimmed.mp3')
                audio_path = trim_audio(audio_path, trimmed_path, start_sec, end_sec)
                report("Trimming complete", 48)

            # Transcription phase (50-80%)
            report("Transcribing with Whisper...", 50, "Uploading to OpenAI...")

            # Get file size for progress estimation
            file_size_mb = os.path.getsize(audio_path) / (1024 * 1024)
            report("Transcribing with Whisper...", 55, f"Processing {file_size_mb:.1f} MB audio")

            transcript = transcribe_audio(audio_path)

            report("Transcription complete", 80, f"Generated {len(transcript.split())} words")

        except TranscriptionError:
            raise
        except Exception as e:
            raise TranscriptionError(f"Failed to transcribe video: {str(e)}")

    return VideoInfo(
        video_id=info['video_id'],
        title=info['title'],
        description=info['description'],
        duration_seconds=video_duration,
        transcript=transcript,
        segment_start=start_sec,
        segment_end=end_sec,
    )

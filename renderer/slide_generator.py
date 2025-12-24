import os
from typing import Dict, Any
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from playwright.async_api import async_playwright


TEMPLATE_DIR = Path(__file__).parent / "templates"
INFOGRAPHIC_WIDTH = 800


class InfographicGenerator:
    """Generates a single infographic PNG from summary data using Playwright."""

    def __init__(self):
        self.env = Environment(loader=FileSystemLoader(TEMPLATE_DIR))
        self.template = self.env.get_template("infographic.html")
        self.playwright = None
        self.browser = None

    async def __aenter__(self):
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch()
        return self

    async def __aexit__(self, *args):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def generate(self, summary_data: Dict[str, Any]) -> bytes:
        """
        Generate infographic PNG from summary data.

        Args:
            summary_data: Dict with keys:
                - title: Video title
                - video_id: YouTube video ID
                - duration_min: Segment duration in minutes
                - segment_label: e.g., "0-20 min" or "Full video"
                - summary: Summary paragraph
                - key_points: List of key point strings
                - processing_time: Processing time in seconds
                - cost: Estimated cost in dollars
                - thumbnail_url: YouTube thumbnail URL

        Returns:
            PNG bytes
        """
        # Clean up key points (remove leading bullets if present)
        clean_points = []
        for point in summary_data.get('key_points', []):
            point = point.strip()
            if point.startswith('-'):
                point = point[1:].strip()
            if point.startswith('•'):
                point = point[1:].strip()
            if point:
                clean_points.append(point)

        # Render HTML
        html = self.template.render(
            title=summary_data['title'],
            thumbnail_url=summary_data.get('thumbnail_url', ''),
            duration_min=summary_data.get('duration_min', 0),
            segment_label=summary_data.get('segment_label', ''),
            summary=summary_data['summary'],
            key_points=clean_points,
            processing_time=summary_data.get('processing_time', '0'),
            cost=summary_data.get('cost', '0.00'),
            word_count=summary_data.get('word_count', '0'),
            tone=summary_data.get('tone', 'informative'),
            speed=summary_data.get('speed', ''),
        )

        # Create page and render
        page = await self.browser.new_page(
            viewport={'width': INFOGRAPHIC_WIDTH, 'height': 800}
        )

        await page.set_content(html)

        # Wait for fonts and images to load
        await page.wait_for_timeout(500)

        # Get actual content height for full-page screenshot
        height = await page.evaluate("document.body.scrollHeight")

        # Resize viewport to content height
        await page.set_viewport_size({'width': INFOGRAPHIC_WIDTH, 'height': height})

        # Take screenshot
        screenshot = await page.screenshot(type='png', full_page=True)
        await page.close()

        return screenshot


async def generate_infographic(summary_data: Dict[str, Any]) -> bytes:
    """Convenience function to generate infographic without manual context management."""
    async with InfographicGenerator() as generator:
        return await generator.generate(summary_data)


# Keep old function name for compatibility but redirect to infographic
async def generate_slides(summary_data: Dict[str, Any]):
    """Deprecated: Use generate_infographic instead. Returns single PNG in list for compatibility."""
    png = await generate_infographic(summary_data)
    return [png]

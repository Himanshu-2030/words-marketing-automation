import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional, List, Tuple
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import imageio_ffmpeg

from config.settings import (
    VIDEO_WIDTH,
    VIDEO_HEIGHT,
    VIDEO_FPS,
    VIDEO_DURATION_SECONDS,
    FONT_PATH,
    BRAND_FONT_PATH,
    APP_ICON_PATH,
    AUDIO_PATH,
    VIDEOS_DIR,
    TEMP_DIR,
    APP_NAME,
    APP_TAGLINE
)
from database.db import log_event


def get_ffmpeg_binary() -> str:
    """Finds the ffmpeg executable on system PATH or falls back to imageio-ffmpeg."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int, draw: ImageDraw.ImageDraw) -> List[str]:
    """Wraps text so no line exceeds max_width in pixels."""
    words = text.split()
    lines = []
    current_line = []

    for word in words:
        test_line = " ".join(current_line + [word])
        bbox = draw.textbbox((0, 0), test_line, font=font)
        line_width = bbox[2] - bbox[0]
        if line_width <= max_width:
            current_line.append(word)
        else:
            if current_line:
                lines.append(" ".join(current_line))
                current_line = [word]
            else:
                lines.append(word)
                current_line = []

    if current_line:
        lines.append(" ".join(current_line))

    return lines


def create_quote_poster(
    quote: str,
    hook: str,
    category: str,
    output_path: Path
) -> None:
    """
    Renders a minimalist, ultra-high-resolution typography poster for the reel.
    Pitch black background, crisp white typography, category pill, and Words branding.
    """
    # 1. Base Canvas (1080 x 1920)
    img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (6, 6, 6, 255))
    draw = ImageDraw.Draw(img)

    # Subtle radial center glow for premium depth
    glow = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    cx, cy = VIDEO_WIDTH // 2, VIDEO_HEIGHT // 2
    # Draw soft subtle dark ellipse
    glow_draw.ellipse((cx - 400, cy - 400, cx + 400, cy + 400), fill=(20, 20, 22, 120))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # 2. Header: Category / Hook Pill (Top: Y ~ 380)
    badge_text = category.upper() if category else "DAILY WISDOM"
    badge_font = ImageFont.truetype(str(BRAND_FONT_PATH), 26)
    badge_bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
    badge_w = badge_bbox[2] - badge_bbox[0]
    badge_h = badge_bbox[3] - badge_bbox[1]

    badge_pad_x = 24
    badge_pad_y = 12
    badge_x = (VIDEO_WIDTH - (badge_w + badge_pad_x * 2)) // 2
    badge_y = 380

    # Draw rounded pill border
    draw.rounded_rectangle(
        (badge_x, badge_y, badge_x + badge_w + badge_pad_x * 2, badge_y + badge_h + badge_pad_y * 2),
        radius=20,
        fill=(18, 18, 18, 200),
        outline=(50, 50, 55, 255),
        width=1
    )
    # Badge text
    draw.text(
        (badge_x + badge_pad_x, badge_y + badge_pad_y - 2),
        badge_text,
        fill=(170, 170, 175, 255),
        font=badge_font
    )

    # 3. Main Quote Typography (Center: Y ~ 650 - 1300)
    # Auto-adjust font size based on text length
    words_count = len(quote.split())
    if words_count <= 8:
        font_size = 62
        line_spacing = 28
    elif words_count <= 15:
        font_size = 54
        line_spacing = 24
    else:
        font_size = 46
        line_spacing = 20

    quote_font = ImageFont.truetype(str(FONT_PATH), font_size)
    max_text_width = VIDEO_WIDTH - 220  # 110px margin on each side

    lines = wrap_text(quote, quote_font, max_text_width, draw)

    # Calculate total height of quote block
    total_text_h = 0
    line_heights = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=quote_font)
        h = bbox[3] - bbox[0]
        line_heights.append(h)
        total_text_h += h + line_spacing
    total_text_h -= line_spacing

    start_y = (VIDEO_HEIGHT // 2) - (total_text_h // 2) - 40

    # Render each quote line centered
    curr_y = start_y
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=quote_font)
        w = bbox[2] - bbox[0]
        x = (VIDEO_WIDTH - w) // 2
        draw.text((x, curr_y), line, fill=(255, 255, 255, 255), font=quote_font)
        curr_y += line_heights.pop(0) + line_spacing

    # 4. Bottom Branding: Words App Icon + Tagline (Y ~ 1620)
    bottom_y = 1620
    icon_size = 64

    if APP_ICON_PATH.exists():
        try:
            icon_img = Image.open(APP_ICON_PATH).convert("RGBA")
            icon_img = icon_img.resize((icon_size, icon_size), Image.Resampling.LANCZOS)

            # Create circular mask for icon
            mask = Image.new("L", (icon_size, icon_size), 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.rounded_rectangle((0, 0, icon_size, icon_size), radius=16, fill=255)

            icon_x = (VIDEO_WIDTH // 2) - (icon_size // 2)
            img.paste(icon_img, (icon_x, bottom_y), mask)
        except Exception as e:
            log_event("WARNING", "video_renderer", f"Could not load icon: {e}")

    # App Title & Subtitle below icon
    title_font = ImageFont.truetype(str(BRAND_FONT_PATH), 30)
    sub_font = ImageFont.truetype(str(FONT_PATH), 22)

    app_title = APP_NAME
    app_bbox = draw.textbbox((0, 0), app_title, font=title_font)
    app_w = app_bbox[2] - app_bbox[0]
    draw.text(((VIDEO_WIDTH - app_w) // 2, bottom_y + icon_size + 16), app_title, fill=(255, 255, 255, 255), font=title_font)

    tagline = "Daily Quotes & Widget • Link in bio"
    tag_bbox = draw.textbbox((0, 0), tagline, font=sub_font)
    tag_w = tag_bbox[2] - tag_bbox[0]
    draw.text(((VIDEO_WIDTH - tag_w) // 2, bottom_y + icon_size + 56), tagline, fill=(140, 140, 145, 255), font=sub_font)

    # Save finalized poster
    img.convert("RGB").save(output_path, "PNG", quality=95)


def render_reel_video(
    post_id: str,
    quote: str,
    hook: str,
    category: str
) -> Path:
    """
    Renders the final vertical 9:16 Instagram Reel MP4 video using FFmpeg.
    Applies smooth fade-in and subtle zoom effect, syncs ambient audio, and outputs
    strictly Meta Instagram-compatible H.264/AAC MP4.
    """
    ffmpeg_exe = get_ffmpeg_binary()

    temp_poster = TEMP_DIR / f"{post_id}_poster.png"
    output_video = VIDEOS_DIR / f"{post_id}.mp4"

    # Step 1: Render typography poster image
    create_quote_poster(quote, hook, category, temp_poster)

    # Step 2: Build FFmpeg filter complex
    # Smooth fade in (0 to 0.8s) and fade out (6.2 to 7.0s), strictly 1080x1920 @ 30fps
    duration = VIDEO_DURATION_SECONDS
    fps = VIDEO_FPS

    video_filter = (
        f"fps={fps},scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},"
        f"fade=t=in:st=0:d=0.8,fade=t=out:st={duration - 0.8}:d=0.8,"
        f"format=yuv420p"
    )

    cmd = [
        ffmpeg_exe, "-y",
        "-loop", "1",
        "-t", str(duration),
        "-i", str(temp_poster)
    ]

    # Include audio if available
    has_audio = AUDIO_PATH.exists()
    if has_audio:
        cmd.extend([
            "-stream_loop", "-1",
            "-t", str(duration),
            "-i", str(AUDIO_PATH),
            "-filter_complex",
            f"[0:v]{video_filter}[v];[1:a]afade=t=in:st=0:d=0.8,afade=t=out:st={duration - 0.8}:d=0.8,volume=0.85[a]",
            "-map", "[v]",
            "-map", "[a]",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ac", "2"
        ])
    else:
        cmd.extend([
            "-vf", video_filter
        ])

    cmd.extend([
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-shortest",
        "-movflags", "+faststart",
        str(output_video)
    ])

    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        # Cleanup temp poster
        if temp_poster.exists():
            temp_poster.unlink()
        log_event("INFO", "video_renderer", f"Successfully rendered video for post {post_id}: {output_video}")
        return output_video
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.decode("utf-8", errors="ignore")
        log_event("ERROR", "video_renderer", f"FFmpeg failed for {post_id}: {stderr[-400:]}")
        raise RuntimeError(f"FFmpeg rendering failed: {stderr[-400:]}")

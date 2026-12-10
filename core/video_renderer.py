import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional, List, Tuple, Dict, Any
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import imageio_ffmpeg

from config.settings import (
    VIDEO_WIDTH,
    VIDEO_HEIGHT,
    VIDEO_FPS,
    VIDEO_DURATION_SECONDS,
    LIVVIC_BOLD_ITALIC_PATH,
    LIVVIC_ITALIC_PATH,
    LIVVIC_SEMIBOLD_ITALIC_PATH,
    LIVVIC_REGULAR_PATH,
    LIVVIC_BOLD_PATH,
    APP_ICON_PATH,
    AUDIO_PATH,
    VIDEOS_DIR,
    TEMP_DIR,
    APP_NAME
)
from core.audio_engine import pick_random_vault_track, master_audio_clip, register_used_track, choose_audio_style
from database.db import log_event


def get_ffmpeg_binary() -> str:
    """Finds the ffmpeg executable on system PATH or falls back to imageio-ffmpeg."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def wrap_text_into_lines(text: str, font: ImageFont.FreeTypeFont, max_width: int, draw: ImageDraw.ImageDraw) -> List[str]:
    """Wraps a paragraph of text so that no line exceeds max_width."""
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


def parse_quote_structure(quote: str) -> Dict[str, Any]:
    """
    Analyzes quote text and detects optimal creative typography layout:
    - 'hero_word': First word is prominent/taller (e.g. 'Sometimes,', 'Silence,', 'Travel,', 'What', 'Be')
    - 'two_stanza': Multi-space separated stanzas for poetic or reflective cadence
    - 'left_editorial': Modern left-aligned minimalist layout
    - 'center_classic': Balanced centered layout
    """
    quote = quote.strip()

    # Check if text already has intentional newlines
    if "\n\n" in quote:
        stanzas = [s.strip() for s in quote.split("\n\n") if s.strip()]
        return {"layout": "two_stanza", "stanzas": stanzas}

    words = quote.split()
    first_word = words[0] if words else ""

    # Hero word candidates: words ending with comma, or punchy 1-word hooks
    hero_triggers = {"sometimes,", "silence,", "discipline,", "freedom,", "travel,", "what", "be", "remember,", "truth,"}
    first_lower = first_word.lower()

    if first_lower in hero_triggers or (len(words) >= 6 and (first_word.endswith(",") or first_lower in {"what", "be"})):
        lead_word = first_word
        remainder = " ".join(words[1:])
        return {
            "layout": "hero_word",
            "lead": lead_word,
            "body": remainder
        }

    # If quote has 2 distinct sentences (e.g. split by period), split into two stanzas
    if ". " in quote:
        parts = quote.split(". ", 1)
        if len(parts) == 2 and len(parts[0].split()) >= 3 and len(parts[1].split()) >= 3:
            stanzas = [parts[0].strip() + ".", parts[1].strip()]
            return {"layout": "two_stanza", "stanzas": stanzas}

    return {"layout": "left_editorial", "text": quote}


def create_quote_poster(
    quote: str,
    output_path: Path,
    layout_override: Optional[str] = None
) -> None:
    """
    Renders an ultra-minimalist, high-end typography poster strictly matching
    the Thoughtful Tone & Words aesthetic:
    - Pure deep black canvas (0, 0, 0)
    - Pure white typography (255, 255, 255) using Livvic Italic / Bold Italic
    - Creative layout styles: hero word multi-scale, stanza breaks, or left-center alignment
    - No distracting pill badges or clutter
    """
    img = Image.new("RGBA", (VIDEO_WIDTH, VIDEO_HEIGHT), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)

    # Typography Fonts (Livvic Normal Italic for elegant minimalist aesthetic)
    quote_font_path = LIVVIC_ITALIC_PATH if LIVVIC_ITALIC_PATH.exists() else LIVVIC_REGULAR_PATH

    struct = parse_quote_structure(quote)
    layout = layout_override or struct.get("layout", "left_editorial")

    # Layout Bounds: Generous right margin (240px) to prevent overlapping with Instagram Reels
    # interaction icons (Like, Comment, Share, Audio Disc), and Left margin (130px).
    margin_left = 130
    margin_right = 240
    max_width = VIDEO_WIDTH - margin_left - margin_right  # 710px safe text column

    # Vertical Anchor: Positioned slightly below center (+80px) for natural human eye level
    vertical_offset = 80

    if layout == "hero_word" and "lead" in struct:
        # Style A: Hero Opener / Stature Word (e.g. 'What', 'Travel,', 'Sometimes,', 'Be')
        hero_word = struct["lead"]
        body_text = struct["body"]

        hero_font = ImageFont.truetype(str(quote_font_path), 116)
        body_font = ImageFont.truetype(str(quote_font_path), 56)

        body_lines = wrap_text_into_lines(body_text, body_font, max_width, draw)

        # Measure dimensions
        hero_bbox = draw.textbbox((0, 0), hero_word, font=hero_font)
        hero_h = hero_bbox[3] - hero_bbox[1]

        line_h = 76
        total_h = hero_h + 24 + (len(body_lines) * line_h)
        start_y = (VIDEO_HEIGHT // 2) - (total_h // 2) + vertical_offset

        # Draw hero word
        draw.text((margin_left, start_y), hero_word, fill=(255, 255, 255, 255), font=hero_font)

        # Draw following body lines
        curr_y = start_y + hero_h + 24
        for line in body_lines:
            draw.text((margin_left, curr_y), line, fill=(255, 255, 255, 255), font=body_font)
            curr_y += line_h

    elif layout == "two_stanza" and "stanzas" in struct:
        # Style B: Stanza Poem / Rhythm Spacing (Two thoughts separated by breathing space)
        stanzas = struct["stanzas"]
        font_size = 54
        line_h = 74
        stanza_gap = 48

        body_font = ImageFont.truetype(str(quote_font_path), font_size)

        all_blocks = []
        total_h = 0
        for i, s in enumerate(stanzas):
            s_lines = wrap_text_into_lines(s, body_font, max_width, draw)
            all_blocks.append(s_lines)
            total_h += len(s_lines) * line_h
            if i > 0:
                total_h += stanza_gap

        start_y = (VIDEO_HEIGHT // 2) - (total_h // 2) + vertical_offset

        curr_y = start_y
        for i, block in enumerate(all_blocks):
            if i > 0:
                curr_y += stanza_gap
            for line in block:
                draw.text((margin_left, curr_y), line, fill=(255, 255, 255, 255), font=body_font)
                curr_y += line_h

    else:
        # Style C: Clean Left-Editorial Minimalist
        words_count = len(quote.split())
        font_size = 58 if words_count <= 12 else 52
        line_h = 80 if words_count <= 12 else 74

        body_font = ImageFont.truetype(str(quote_font_path), font_size)
        lines = wrap_text_into_lines(quote, body_font, max_width, draw)

        total_h = len(lines) * line_h
        start_y = (VIDEO_HEIGHT // 2) - (total_h // 2) + vertical_offset

        curr_y = start_y
        for line in lines:
            draw.text((margin_left, curr_y), line, fill=(255, 255, 255, 255), font=body_font)
            curr_y += line_h

    # 4. Subtle, Sophisticated Gray Brand Footer (App Icon + Words + Link in Bio)
    img = draw_minimalist_brand_footer(img)

    # Save high-res poster (RGB PNG)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output_path, "PNG", quality=98)


def draw_minimalist_brand_footer(img: Image.Image) -> Image.Image:
    """
    Renders an ultra-refined, non-intrusive subtle gray brand footer:
    - Rounded App Icon (squircle with subtle 1px border)
    - "Words" in muted silver-gray (Livvic Bold)
    - "daily quotes & widget  •  link in bio" in quiet slate-gray (Livvic Italic)
    Positioned safely in the center-bottom zone away from Instagram Reels UI overlays.
    """
    draw = ImageDraw.Draw(img)
    icon_size = 46
    icon_y = 1660

    if APP_ICON_PATH.exists():
        try:
            raw_icon = Image.open(APP_ICON_PATH).convert("RGBA")
            ic = raw_icon.resize((icon_size, icon_size), Image.Resampling.LANCZOS)

            # Squircle mask with smooth anti-aliased corners
            mask = Image.new("L", (icon_size * 2, icon_size * 2), 0)
            mdraw = ImageDraw.Draw(mask)
            mdraw.rounded_rectangle((0, 0, icon_size * 2, icon_size * 2), radius=24, fill=255)
            mask = mask.resize((icon_size, icon_size), Image.Resampling.LANCZOS)

            icon_x = (VIDEO_WIDTH - icon_size) // 2
            img.paste(ic, (icon_x, icon_y), mask)

            # Ultra-subtle border around icon
            draw.rounded_rectangle(
                (icon_x, icon_y, icon_x + icon_size, icon_y + icon_size),
                radius=12,
                outline=(55, 55, 62, 200),
                width=1
            )
        except Exception as e:
            log_event("WARNING", "video_renderer", f"Failed to render app icon: {e}")

    # App title & bio callout in refined, muted gray typography
    bold_font_path = LIVVIC_BOLD_PATH if LIVVIC_BOLD_PATH.exists() else LIVVIC_BOLD_ITALIC_PATH
    italic_font_path = LIVVIC_ITALIC_PATH if LIVVIC_ITALIC_PATH.exists() else bold_font_path

    title_font = ImageFont.truetype(str(bold_font_path), 24)
    tag_font = ImageFont.truetype(str(italic_font_path), 20)

    # 1. "Words" (Soft silver gray)
    app_text = APP_NAME
    app_bbox = draw.textbbox((0, 0), app_text, font=title_font)
    app_w = app_bbox[2] - app_bbox[0]
    draw.text(
        ((VIDEO_WIDTH - app_w) // 2, icon_y + icon_size + 14),
        app_text,
        fill=(190, 190, 196, 255),
        font=title_font
    )

    # 2. Tagline / Link in bio (Quiet slate gray)
    tagline_text = "daily quotes & widget  •  link in bio"
    tag_bbox = draw.textbbox((0, 0), tagline_text, font=tag_font)
    tag_w = tag_bbox[2] - tag_bbox[0]
    draw.text(
        ((VIDEO_WIDTH - tag_w) // 2, icon_y + icon_size + 48),
        tagline_text,
        fill=(120, 120, 128, 255),
        font=tag_font
    )

    return img


def render_reel_video(
    post_id: str,
    quote: str,
    hook: str = "",
    category: str = "",
    layout_override: Optional[str] = None,
    audio_track: Optional[Path] = None,
    audio_style: Optional[str] = None
) -> Tuple[Path, Path]:
    """
    Renders the final vertical 9:16 Instagram Reel MP4 video and high-res cover image.
    NO fade-in from black: frame 0 starts immediately with the quote crisp and legible.
    Dynamically attaches audio from the Audio Vault with chosen mastering style (normal | slowed_reverb).
    Returns: (output_video_path, output_cover_path)
    """
    ffmpeg_exe = get_ffmpeg_binary()

    temp_poster = TEMP_DIR / f"{post_id}_poster.png"
    output_cover = VIDEOS_DIR / f"{post_id}_cover.png"
    output_video = VIDEOS_DIR / f"{post_id}.mp4"

    # Step 1: Render typography poster image
    create_quote_poster(quote, temp_poster, layout_override=layout_override)

    # Copy poster as official cover image
    shutil.copyfile(temp_poster, output_cover)

    # Step 2: Prepare mastered audio clip from vault
    duration = VIDEO_DURATION_SECONDS
    fps = VIDEO_FPS
    chosen_audio = audio_track or pick_random_vault_track()
    resolved_style = audio_style or choose_audio_style()

    temp_audio_clip = None
    if chosen_audio and chosen_audio.exists():
        temp_audio_clip = TEMP_DIR / f"{post_id}_mastered_audio.aac"
        try:
            master_audio_clip(
                input_audio=chosen_audio,
                output_audio=temp_audio_clip,
                duration_seconds=duration,
                style=resolved_style
            )
            register_used_track(chosen_audio)
            log_event("INFO", "video_renderer", f"Audio selected: {chosen_audio.name} ({resolved_style})")
        except Exception as e:
            log_event("WARNING", "video_renderer", f"Audio mastering failed, falling back: {e}")
            temp_audio_clip = None

    # Step 3: Build FFmpeg video command (100% constant brightness for seamless infinite looping — NO fade-out dim)
    video_filter = (
        f"fps={fps},scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},"
        f"format=yuv420p"
    )

    cmd = [
        ffmpeg_exe, "-y",
        "-loop", "1",
        "-t", str(duration),
        "-i", str(temp_poster)
    ]

    if temp_audio_clip and temp_audio_clip.exists():
        cmd.extend([
            "-i", str(temp_audio_clip),
            "-vf", video_filter,
            "-c:a", "copy"
        ])
    elif AUDIO_PATH.exists():
        cmd.extend([
            "-stream_loop", "-1",
            "-t", str(duration),
            "-i", str(AUDIO_PATH),
            "-filter_complex",
            f"[0:v]{video_filter}[v];[1:a]afade=t=in:st=0:d=0.7:curve=qsin,afade=t=out:st={duration - 0.7}:d=0.7:curve=qsin,volume=0.85[a]",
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
        "-crf", "19",
        "-shortest",
        "-movflags", "+faststart",
        str(output_video)
    ])

    log_event("INFO", "video_renderer", f"Rendering minimalist Reel video {output_video.name}...")
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    if proc.returncode != 0:
        err = f"FFmpeg failed with exit code {proc.returncode}: {proc.stderr[-400:]}"
        log_event("ERROR", "video_renderer", err)
        raise RuntimeError(err)

    log_event("INFO", "video_renderer", f"Successfully rendered {output_video.name} ({duration}s, 1080x1920)")
    return output_video, output_cover

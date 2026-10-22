"""Thumbnail composition module for 1280x720 output under 2 MB."""
import logging
import os
from typing import Any, Dict, List, Optional
from PIL import Image, ImageDraw, ImageFont
from core.project import Project
from core.ai.base import LLMProvider
from core.thumbnails.candidates import extract_candidates
from core.thumbnails.cutout import remove_background

logger = logging.getLogger(__name__)

def generate_thumbnail_titles(project: Project, provider: LLMProvider) -> List[str]:
    """Generate 3-5 punchy title options (max 5 words each) via LLM."""
    prompt = (
        f"Generate 3 punchy YouTube thumbnail titles for project '{project.name}'.\n"
        f"Story context: {project.story_so_far[:150]}\n"
        "Rules: Maximum 5 words each, high curiosity, bold and exciting."
    )
    try:
        resp = provider.generate_text(prompt, system_prompt="You are a YouTube thumbnail title expert.")
        lines = [line.strip("- *12345. ") for line in resp.strip().split("\n") if line.strip()]
        return lines[:3] if lines else ["INSANE PLOT TWIST", "THE ULTIMATE FIGHT", "SHOCKING REVEAL"]
    except Exception:
        return ["INSANE PLOT TWIST", "THE ULTIMATE FIGHT", "SHOCKING REVEAL"]

def compose_thumbnails(
    project: Project,
    output_dir: str = "thumbs/",
    llm_provider: Optional[LLMProvider] = None
) -> List[str]:
    """Compose 3 thumbnail variants (1280x720, <2MB) with blurred background, cutout subject, and title."""
    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    candidates = extract_candidates(project, os.path.join(output_dir, "candidates"))
    if not candidates:
        # Create blank fallback base image
        base = Image.new("RGB", (1280, 720), color=(30, 30, 50))
        fallback_path = os.path.join(output_dir, "fallback_base.jpg")
        base.save(fallback_path)
        candidates = [fallback_path]

    titles = ["INSANE TWIST", "HEATED BATTLE", "SHOCKING TRUTH"]
    if llm_provider:
        titles = generate_thumbnail_titles(project, llm_provider)

    created_files = []
    for i in range(3):
        cand_path = candidates[i % len(candidates)]
        title = titles[i % len(titles)]

        # Base background: blurred and graded
        bg = Image.open(cand_path).convert("RGB").resize((1280, 720))
        from PIL import ImageFilter
        bg = bg.filter(ImageFilter.GaussianBlur(15))

        # Subject cutout
        cutout_path = os.path.join(output_dir, f"cutout_{i+1}.png")
        remove_background(cand_path, cutout_path)

        if os.path.exists(cutout_path):
            subject = Image.open(cutout_path).convert("RGBA")
            # Resize subject to fit nicely on the right
            subject.thumbnail((600, 650))
            bg.paste(subject, (650, 50), subject)

        # Draw bold outlined title text
        draw = ImageDraw.Draw(bg)
        try:
            font = ImageFont.truetype("arial.ttf", 72)
        except IOError:
            font = ImageFont.load_default()

        # Text position and outline for high click-through rate (CTR)
        text_x, text_y = 60, 280
        # Outline
        for dx, dy in [(-3,-3), (3,-3), (-3,3), (3,3), (0,-3), (0,3), (-3,0), (3,0)]:
            draw.text((text_x + dx, text_y + dy), title, font=font, fill=(0, 0, 0))
        # Main text (yellow/white)
        draw.text((text_x, text_y), title, font=font, fill=(255, 255, 0))

        out_path = os.path.join(output_dir, f"thumbnail_{i+1}.jpg")
        bg.save(out_path, "JPEG", quality=85, optimize=True)
        created_files.append(out_path)

    return created_files

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

_MEDS = [
    ("Tab Glycomet", "500 mg", "Tablet", "1 tablet", "BD", "PO", "30 days"),
    ("Tab Telma", "40 mg", "Tablet", "1 tablet", "OD", "PO", "30 days"),
    ("Cap Omez", "20 mg", "Capsule", "1 capsule", "OD", "PO", "14 days"),
    ("Tab Atorva", "10 mg", "Tablet", "1 tablet", "HS", "PO", "30 days"),
    ("Tab Ecosprin", "75 mg", "Tablet", "1 tablet", "OD", "PO", "30 days"),
    ("Syr Augmentin", "228.5 mg/5ml", "Syrup", "5 ml", "BD", "PO", "5 days"),
    ("Tab Thyronorm", "50 mcg", "Tablet", "1 tablet", "OD", "PO", "60 days"),
    ("Tab Lasix", "40 mg", "Tablet", "1 tablet", "OD", "PO", "15 days"),
]


def _render_rx_image(
    lines: list[str],
    *,
    width: int = 1000,
    height: int = 700,
    rotate_deg: float = 0.0,
    blur_radius: float = 0.0,
    low_contrast: bool = False,
    noisy: bool = False,
    seed: int = 42,
) -> Image.Image:
    bg = (225, 225, 225) if low_contrast else (255, 255, 255)
    fg = (120, 120, 120) if low_contrast else (15, 15, 15)
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont
    small_font: ImageFont.FreeTypeFont | ImageFont.ImageFont
    try:
        font = ImageFont.truetype("arial.ttf", 26)
        small_font = ImageFont.truetype("arial.ttf", 20)
    except OSError:
        font = ImageFont.load_default()
        small_font = font

    draw.text((48, 36), "CHANDRAPURI CLINIC - SYNTHETIC RX", fill=fg, font=small_font)
    draw.text((48, 70), "Date: 2026-12-15   Rx ID: SYN-001", fill=fg, font=small_font)
    draw.line([(48, 108), (width - 48, 108)], fill=fg, width=2)

    y = 135
    for line in lines:
        draw.text((54, y), line, fill=fg, font=font)
        y += 58

    if noisy:
        rng = random.Random(seed)
        px = img.load()
        if px is not None:
            for _ in range(int(width * height * 0.015)):
                rx = rng.randrange(0, width)
                ry = rng.randrange(0, height)
                delta = rng.randint(-35, 35)
                rgb_px = px[rx, ry]
                if isinstance(rgb_px, tuple) and len(rgb_px) >= 3:
                    r, g, b = rgb_px[0], rgb_px[1], rgb_px[2]
                    px[rx, ry] = (max(0, min(255, r + delta)), max(0, min(255, g + delta)), max(0, min(255, b + delta)))

    if rotate_deg:
        img = img.rotate(rotate_deg, expand=True, fillcolor=bg)
    if blur_radius > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    return img


def generate_synthetic_corpus(output_dir: Path, *, per_category: int = 3) -> Path:
    """Generate a deterministic, non-PHI synthetic prescription corpus for benchmarking."""
    output_dir.mkdir(parents=True, exist_ok=True)
    fixtures_dir = output_dir / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    categories: list[tuple[str, str, dict[str, Any]]] = [
        ("clean_printed", "png", {"rotate_deg": 0.0, "blur_radius": 0.0, "low_contrast": False, "noisy": False}),
        ("scanned_noisy", "png", {"rotate_deg": 0.0, "blur_radius": 0.4, "low_contrast": False, "noisy": True}),
        ("rotated_photo", "png", {"rotate_deg": 4.5, "blur_radius": 0.2, "low_contrast": False, "noisy": True}),
        ("poor_quality", "png", {"rotate_deg": 1.5, "blur_radius": 1.4, "low_contrast": True, "noisy": True}),
        ("multipage_pdf", "pdf", {"rotate_deg": 0.0, "blur_radius": 0.0, "low_contrast": False, "noisy": False}),
    ]
    splits = ["development", "validation", "test"]
    samples: list[dict[str, Any]] = []

    for cat_idx, (category, fmt, style) in enumerate(categories):
        for i in range(per_category):
            split = splits[i % len(splits)]
            sample_id = f"{category}_{i+1:03d}"
            source_group_id = f"grp_{cat_idx}_{i}"
            med_a = _MEDS[(cat_idx * 3 + i) % len(_MEDS)]
            med_b = _MEDS[(cat_idx * 3 + i + 2) % len(_MEDS)]

            def _line_str(m: tuple[str, str, str, str, str, str, str]) -> str:
                return f"{m[0]} {m[1]} - {m[3]} {m[4]} {m[5]} for {m[6]}"

            line_a = _line_str(med_a)
            line_b = _line_str(med_b)
            items = [
                {
                    "medication_name": med_a[0].split(" ", 1)[1],
                    "strength": med_a[1],
                    "dose": med_a[3],
                    "frequency": med_a[4],
                    "route": med_a[5],
                    "duration": med_a[6],
                },
                {
                    "medication_name": med_b[0].split(" ", 1)[1],
                    "strength": med_b[1],
                    "dose": med_b[3],
                    "frequency": med_b[4],
                    "route": med_b[5],
                    "duration": med_b[6],
                },
            ]

            if fmt == "png":
                rel = f"fixtures/{sample_id}.png"
                fp = output_dir / rel
                img = _render_rx_image([line_a, line_b], seed=100 + cat_idx * 10 + i, **style)
                img.save(fp, format="PNG")
                content_type = "image/png"
                ref_text = f"CHANDRAPURI CLINIC - SYNTHETIC RX\nDate: 2026-12-15 Rx ID: SYN-001\n{line_a}\n{line_b}"
            else:
                import pymupdf
                fitz: Any = pymupdf

                rel = f"fixtures/{sample_id}.pdf"
                fp = output_dir / rel
                pdf = fitz.open()
                for page_lines in ([line_a], [line_b]):
                    img = _render_rx_image(page_lines, seed=200 + i)
                    buf = fp.with_suffix(".tmp.png")
                    img.save(buf, format="PNG")
                    page = pdf.new_page(width=1000, height=700)
                    page.insert_image(page.rect, filename=str(buf))
                    buf.unlink(missing_ok=True)
                pdf.save(fp)
                pdf.close()
                content_type = "application/pdf"
                ref_text = f"CHANDRAPURI CLINIC - SYNTHETIC RX\nDate: 2026-12-15 Rx ID: SYN-001\n{line_a}\n{line_b}"

            sha = hashlib.sha256(fp.read_bytes()).hexdigest()
            samples.append(
                {
                    "sample_id": sample_id,
                    "split": split,
                    "category": category,
                    "source_group_id": source_group_id,
                    "relative_path": rel,
                    "content_type": content_type,
                    "sha256_hex": sha,
                    "reference_text": ref_text,
                    "items": items,
                }
            )

    manifest = {"dataset_version": "synthetic-rx-v1.0", "samples": samples}
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path

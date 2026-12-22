"""Generate crisp corporate multi-resolution .ico and .png icons for OfficeLabel Pro."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def generate_app_icons(output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded corporate navy/blue container
    draw.rounded_rectangle([16, 16, 240, 240], radius=44, fill=(29, 78, 216, 255))
    # Subtle inner border highlight
    draw.rounded_rectangle([20, 20, 236, 236], radius=40, outline=(96, 165, 250, 140), width=3)

    # White label sheet card
    draw.rounded_rectangle([54, 42, 202, 214], radius=14, fill=(255, 255, 255, 255))

    # 2x3 label cells inside the sheet
    cell_color = (219, 234, 254, 255)
    cell_border = (59, 130, 246, 255)
    line_color = (30, 64, 175, 255)

    for row in range(3):
        for col in range(2):
            x0 = 68 + col * 63
            y0 = 58 + row * 48
            x1 = x0 + 57
            y1 = y0 + 38
            draw.rounded_rectangle([x0, y0, x1, y1], radius=5, fill=cell_color, outline=cell_border, width=2)
            # Clean address lines inside each label cell
            draw.rectangle([x0 + 8, y0 + 10, x1 - 12, y0 + 14], fill=line_color)
            draw.rectangle([x0 + 8, y0 + 19, x1 - 18, y0 + 22], fill=(100, 116, 139, 255))
            draw.rectangle([x0 + 8, y0 + 26, x1 - 24, y0 + 29], fill=(148, 163, 184, 255))

    png_path = output_dir / "app_icon.png"
    ico_path = output_dir / "app_icon.ico"
    img.save(png_path, format="PNG")
    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return png_path, ico_path


if __name__ == "__main__":
    p, i = generate_app_icons(Path(__file__).resolve().parent.parent / "assets" / "icons")
    print(f"Generated: {p} and {i}")

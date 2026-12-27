from PIL import Image, ImageDraw, ImageEnhance

INPUT_PNG = "logo.png"
OUTPUT_ICO = "icon.ico"
USE_BADGE = True       # True = sleek dark rounded-square tile; False = transparent
VERTICAL_BOOST = 1.65  # Makes the thin 256x75 wave taller and easier to see at 24px

img = Image.open(INPUT_PNG).convert("RGBA")

# Tight crop ignoring faint edge pixels
alpha = img.getchannel("A")
bbox = alpha.point(lambda a: 255 if a > 20 else 0).getbbox()
if bbox:
    img = img.crop(bbox)

# Slightly boost contrast/color so thin lines stay crisp when scaled down
img = ImageEnhance.Color(img).enhance(1.25)

target = 256
canvas = Image.new("RGBA", (target, target), (0, 0, 0, 0))

if USE_BADGE:
    # Draw a modern dark rounded-square tile with a subtle border
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle(
        [8, 8, target - 9, target - 9],
        radius=54,
        fill=(22, 22, 28, 255),
        outline=(70, 70, 85, 255),
        width=4,
    )
    max_w = int(target * 0.86)
else:
    max_w = target

# Scale to fill width, and boost height so it doesn't disappear on the taskbar
scale = max_w / img.width
new_w = max_w
new_h = min(int(target * 0.82), int(img.height * scale * VERTICAL_BOOST))
img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

canvas.paste(img, ((target - new_w) // 2, (target - new_h) // 2), img)

canvas.save(
    OUTPUT_ICO,
    format="ICO",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print(f"Saved {OUTPUT_ICO} (wave size: {new_w}x{new_h}, badge={USE_BADGE})")
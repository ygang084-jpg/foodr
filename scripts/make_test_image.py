from PIL import Image, ImageDraw

img = Image.new("RGB", (500, 300), "white")
draw = ImageDraw.Draw(img)

draw.rectangle([20, 20, 480, 280], outline="black", width=3)
items = ["Milk", "Eggs", "Tomato", "Cheese", "Spinach"]
for i, item in enumerate(items):
    draw.text((50, 40 + i * 40), f"- {item}", fill="black")

img.save("scripts/test_fridge.png")
print("saved scripts/test_fridge.png")

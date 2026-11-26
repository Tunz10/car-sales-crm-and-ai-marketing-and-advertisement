"""Marketing studio for the Car Sales CRM.

Type a request such as "make a car advertisement for the Togg T10X" and get:
  * an ad plan (headline per scene, call to action, caption, hashtags) written by Claude,
    or by a built-in template when no Anthropic API key is set
  * a social media post image (PNG)
  * an animated video ad (MP4) rendered on this computer with Pillow + ffmpeg, with music and sound effects
  * a prompt you can paste into a realistic AI video generator (Sora, Veo, Kling, ...)

Only the AI copywriting step uses the internet (the request and the car list go to the Claude API).
Photos, rendering and the finished files stay on this computer, in ./marketing_output.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import wave
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from pydantic import BaseModel, Field

Image.MAX_IMAGE_PIXELS = 60_000_000  # refuse decompression-bomb images (about 60 megapixels max)

BASE = Path(__file__).resolve().parent
OUT_DIR = BASE / "marketing_output"
CAR_PHOTOS = BASE / "static" / "cars"      # real photos of our stock, uploaded from the Marketing page
MOOD_PHOTOS = BASE / "static" / "img"      # generic demo photos
MODEL = "claude-opus-5-5"

INK, COPPER, SAND, CREAM = (20, 27, 43), (200, 86, 46), (245, 241, 234), (255, 248, 239)

# What each demo photo shows, so the copywriter can pick a fitting one per scene
MOOD = {
    "coast.jpg": "white electric car on a coastal mountain road, calm and green",
    "dealership.jpg": "red sports coupe in front of a dealership, bold and sporty",
    "driver.jpg": "driver's hands on the steering wheel, city lights at dusk, no brand visible",
    "front.jpg": "dark car front view on an empty road, dramatic sky, powerful",
    "road.jpg": "black luxury sedan driving on a motorway, motion and comfort",
    "showroom.jpg": "silver sports car in a dark showroom, premium",
    "street.jpg": "blue coupe side view on a city street, urban style",
}

VIDEO_FORMATS = {"Reels / TikTok (9:16)": (1080, 1920), "Square feed (1:1)": (1080, 1080),
                 "YouTube / Web (16:9)": (1920, 1080)}
POST_FORMATS = {"Instagram portrait (4:5)": (1080, 1350), "Square (1:1)": (1080, 1080),
                "Story (9:16)": (1080, 1920)}
LANGUAGES = ["English", "Türkçe"]


# ---------- The ad plan ----------
class Scene(BaseModel):
    headline: str = Field(description="2-5 punchy words shown big on screen")
    subline: str = Field(description="one short supporting line, at most 9 words")
    photo: str = Field(description="one file name from the photo list")


class AdPlan(BaseModel):
    car: str = Field(description="the featured car exactly as 'Brand Model' from the stock list")
    title: str = Field(description="short internal campaign name")
    scenes: list[Scene] = Field(description="3 or 4 scenes, about 3 seconds each")
    cta: str = Field(description="call to action on the final card, at most 6 words")
    caption: str = Field(description="social media caption, 2-4 short lines, may use 1-3 emojis")
    hashtags: list[str] = Field(description="6-10 hashtags without the # sign")
    video_prompt: str = Field(description="60-120 word cinematic description of the same ad for a "
                                          "realistic text-to-video model, in English")


@dataclass
class Brand:
    dealer: str = "Car Sales CRM"
    phone: str = ""
    language: str = "English"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "car"


def car_label(row) -> str:
    return f"{row['brand']} {row['model']}"


def car_photo(brand: str, model: str) -> Path | None:
    for ext in (".jpg", ".png"):
        p = CAR_PHOTOS / f"{slug(brand + ' ' + model)}{ext}"
        if p.exists():
            return p
    return None


def save_car_photo(brand: str, model: str, file) -> Path:
    CAR_PHOTOS.mkdir(parents=True, exist_ok=True)
    img = ImageOps.exif_transpose(Image.open(file)).convert("RGB")
    img.thumbnail((2400, 2400))
    path = CAR_PHOTOS / f"{slug(brand + ' ' + model)}.jpg"
    img.save(path, quality=92)
    return path


def find_car(request: str, cars: pd.DataFrame) -> pd.Series:
    """The car the request talks about; otherwise a segment keyword; otherwise the car with most stock."""
    text = request.lower()
    best, best_score = None, 0
    for _, r in cars.iterrows():
        score = 3 * (str(r["model"]).lower() in text) + 2 * (str(r["brand"]).lower() in text)
        if score > best_score:
            best, best_score = r, score
    if best is not None:
        return best
    keywords = {"Electric": ["electric", "ev", "elektrik"], "SUV": ["suv", "family", "aile", "arazi"],
                "Premium": ["luxury", "premium", "lüks", "luks"], "Economy": ["cheap", "budget", "ekonomik", "uygun"],
                "Mid-size": ["sedan", "hybrid", "hibrit"]}
    in_stock = cars[cars["stock"] > 0] if (cars["stock"] > 0).any() else cars
    for seg, words in keywords.items():
        if any(re.search(rf"\b{w}\b", text) for w in words) and (in_stock["segment"] == seg).any():
            return in_stock[in_stock["segment"] == seg].sort_values("stock", ascending=False).iloc[0]
    return in_stock.sort_values(["stock", "year"], ascending=False).iloc[0]


SYSTEM = """You are the creative director of a car dealership's marketing team. You turn a short request
into a social media video ad and post. Rules:
- Feature exactly one car, chosen from the stock list (use the car the request names, or the best fit).
- Only claim facts that are in the stock data (price, fuel, year, description). Never invent specs,
  discounts or finance offers that the request does not mention.
- Headlines are short and punchy; the story goes hook -> benefit -> proof/feeling.
- Pick each scene's photo from the photo list by its description; a photo marked REAL shows the actual car,
  use it for at least the first scene.
- Write headline, subline, cta, caption and hashtags in the requested language; video_prompt always in English."""


def ask_claude(request: str, car: pd.Series, cars: pd.DataFrame, photos: dict[str, str], brand: Brand,
               api_key: str | None) -> AdPlan:
    import anthropic

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    stock = cars[["brand", "model", "year", "segment", "price", "fuel", "stock", "description"]].to_csv(index=False)
    photo_list = "\n".join(f"- {name}: {desc}" for name, desc in photos.items())
    user = (f"Request: {request}\n\nLanguage: {brand.language}\nDealer name: {brand.dealer}\n"
            f"Suggested car (from the request): {car_label(car)}\n\nStock list (prices in GBP):\n{stock}\n"
            f"Photo list:\n{photo_list}")
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=8000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        messages=[{"role": "user", "content": user}],
        output_format=AdPlan,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError("Claude did not return an ad plan for this request.")
    return response.parsed_output


COPY = {
    "English": {
        "Economy": [("Smart money.", "Low running costs, every single day"), ("City ready.", "Easy to park, easy to love")],
        "Mid-size": [("Room for everything.", "Comfort for every journey"), ("Built for the long run.", "Reliable, efficient, refined")],
        "SUV": [("Go further.", "Space for the whole family"), ("Every road. Every weekend.", "Confidence in every season")],
        "Premium": [("Pure presence.", "Luxury you can feel"), ("Drive the difference.", "Precision in every detail")],
        "Electric": [("Silent power.", "Zero emissions, all the thrill"), ("Charge ahead.", "The future is already here")],
        "hook": "Meet the new {car}", "price": "From £{price:,}", "cta": "Book your test drive",
        "caption": "{car} is waiting for you at {dealer}. {desc}.\nBook a test drive today 🚗",
        "tags": ["newcar", "cardealer", "testdrive", "carsofinstagram", "drive"],
    },
    "Türkçe": {
        "Economy": [("Akıllı tercih.", "Her gün düşük yakıt masrafı"), ("Şehre hazır.", "Kolay park, kolay sevilir")],
        "Mid-size": [("Her şeye yer var.", "Her yolculukta konfor"), ("Uzun yollar için.", "Güvenilir, verimli, şık")],
        "SUV": [("Daha uzağa git.", "Tüm aile için geniş alan"), ("Her yol, her hafta sonu.", "Her mevsimde güven")],
        "Premium": [("Saf karizma.", "Hissedilen lüks"), ("Farkı sür.", "Her detayda kusursuzluk")],
        "Electric": [("Sessiz güç.", "Sıfır emisyon, tam heyecan"), ("Geleceği şarj et.", "Gelecek şimdi burada")],
        "hook": "Yeni {car} ile tanışın", "price": "£{price:,}'dan başlayan fiyatlarla", "cta": "Test sürüşü için arayın",
        "caption": "{car} sizi {dealer}'da bekliyor. {desc}.\nHemen test sürüşü randevusu alın 🚗",
        "tags": ["sıfıraraç", "otomobil", "testsürüşü", "araba", "galeri"],
    },
}


def template_plan(request: str, car: pd.Series, photos: dict[str, str], brand: Brand) -> AdPlan:
    """Offline fallback: a solid ad from fixed copy, so the studio works without an API key."""
    c = COPY.get(brand.language, COPY["English"])
    name = car_label(car)
    lines = c.get(car["segment"], c["Mid-size"])
    real = [p for p, d in photos.items() if d.startswith("REAL")]
    mood_pick = {"Electric": ["coast.jpg", "driver.jpg", "road.jpg"], "SUV": ["coast.jpg", "front.jpg", "driver.jpg"],
                 "Premium": ["showroom.jpg", "road.jpg", "driver.jpg"], "Economy": ["street.jpg", "driver.jpg", "coast.jpg"],
                 "Mid-size": ["road.jpg", "driver.jpg", "street.jpg"]}.get(car["segment"], ["road.jpg", "driver.jpg", "street.jpg"])
    pics = (real[:1] + ["driver.jpg"] + real[:1]) if real else mood_pick
    scenes = [Scene(headline=c["hook"].format(car=name), subline=f"{car['year']} · {car['fuel']}", photo=pics[0]),
              Scene(headline=lines[0][0], subline=lines[0][1], photo=pics[1]),
              Scene(headline=lines[1][0], subline=c["price"].format(price=int(car["price"])), photo=pics[2])]
    fuel, seg = str(car["fuel"]).lower(), str(car["segment"]).lower()
    kind = seg if fuel == seg else f"{fuel} {seg}"
    tags = [slug(car["brand"]).replace("-", ""), slug(car["model"]).replace("-", ""), *c["tags"]]
    return AdPlan(
        car=name, title=f"{name} - {datetime.now():%b %Y}", scenes=scenes, cta=c["cta"],
        caption=c["caption"].format(car=name, dealer=brand.dealer, desc=str(car["description"]).rstrip(".")),
        hashtags=tags,
        video_prompt=(f"Cinematic 15-second car commercial for a {car['year']} {name} ({kind}). Opening: slow dolly shot of the car at golden hour, light "
                      f"sweeping over the bodywork. Middle: tracking shot on an open coastal road, close-ups of "
                      f"headlights, wheels and the interior, a driver smiling. End: the car parked in front of a "
                      f"modern dealership at dusk. Shallow depth of field, anamorphic lens flares, smooth gimbal "
                      f"movement, premium color grade, no text on screen."),
    )


def make_plan(request: str, cars: pd.DataFrame, brand: Brand, api_key: str | None, car_override: str | None = None):
    """Returns (plan, car_row, photo_pool, note). Falls back to the template if Claude is unavailable."""
    car = cars[cars.apply(car_label, axis=1) == car_override].iloc[0] if car_override else find_car(request, cars)
    photos = dict(MOOD)
    real = car_photo(car["brand"], car["model"])
    if real:
        photos = {real.name: f"REAL photo of the {car_label(car)}", **photos}
    note = ""
    if api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        try:
            plan = ask_claude(request, car, cars, photos, brand, api_key)
            match = cars[cars.apply(car_label, axis=1).str.lower() == plan.car.lower()]
            if car_override is None and not match.empty:
                car = match.iloc[0]
                real = car_photo(car["brand"], car["model"])
                photos = ({real.name: f"REAL photo of the {car_label(car)}", **MOOD} if real else dict(MOOD))
            plan.car = car_label(car)
            note = "Ad written by Claude."
        except Exception as e:  # no key, no internet, refusal...: still deliver an ad
            plan = template_plan(request, car, photos, brand)
            note = f"Claude was not available ({type(e).__name__}: {str(e)[:160]}); used the built-in template."
    else:
        plan = template_plan(request, car, photos, brand)
        note = "No Anthropic API key set - used the built-in template. Add a key for AI-written ads."
    plan.scenes = [s for s in plan.scenes if s.headline.strip()][:4] or template_plan(request, car, photos, brand).scenes
    for k, sc in enumerate(plan.scenes):
        if sc.photo not in photos:
            sc.photo = list(photos)[k % len(photos)]
    plan.hashtags = [h.lstrip("#").replace(" ", "") for h in plan.hashtags if h.strip()][:10]
    return plan, car, photos, note


# ---------- Drawing helpers ----------
FONT_FILES = {
    "black": ["/System/Library/Fonts/Supplemental/Arial Black.ttf", "C:/Windows/Fonts/ariblk.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "bold": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "regular": ["/System/Library/Fonts/Supplemental/Arial.ttf", "C:/Windows/Fonts/arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
}


@lru_cache(maxsize=64)
def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_FILES[kind]:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def wrap(text: str, f: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines, line = [], ""
    for word in str(text).split():
        test = f"{line} {word}".strip()
        if f.getlength(test) <= max_w or not line:
            line = test
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def text_layer(text: str, kind: str, size: int, max_w: int, fill=CREAM, spacing: float = 1.08,
               shadow: bool = True) -> Image.Image:
    """Wrapped text on a transparent layer; shrinks the font until it fits in 3 lines."""
    f = font(kind, size)
    lines = wrap(text, f, max_w)
    while len(lines) > 3 and size > 20:
        size = int(size * 0.88)
        f = font(kind, size)
        lines = wrap(text, f, max_w)
    lh = int(size * spacing)
    w = int(max(f.getlength(l) for l in lines)) + 12 if lines else 1
    h = lh * len(lines) + int(size * 0.35)
    layer = Image.new("RGBA", (w, max(h, 1)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i, l in enumerate(lines):
        d.text((4, i * lh), l, font=f, fill=fill)
    if shadow:
        sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        sh.putalpha(layer.getchannel("A").filter(ImageFilter.GaussianBlur(size / 10)).point(lambda a: int(a * 0.55)))
        layer = Image.alpha_composite(sh, layer)
    return layer


def faded(layer: Image.Image, opacity: float) -> Image.Image:
    if opacity >= 1:
        return layer
    out = layer.copy()
    out.putalpha(layer.getchannel("A").point(lambda a: int(a * max(0.0, opacity))))
    return out


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def ramp(t: float, start: float, length: float) -> float:
    return ease((t - start) / length)


def load_photo(name: str) -> Image.Image:
    name = Path(str(name)).name  # never leave the photo folders
    for folder in (CAR_PHOTOS, MOOD_PHOTOS):
        if name and (folder / name).is_file():
            return ImageOps.exif_transpose(Image.open(folder / name)).convert("RGB")
    return Image.open(MOOD_PHOTOS / "road.jpg").convert("RGB")


def cover(img: Image.Image, w: int, h: int, zoom: float = 1.0, cx: float = 0.5, cy: float = 0.55) -> Image.Image:
    """Crop the photo to fill w x h (like CSS background-size: cover), zoomed around (cx, cy)."""
    sw, sh = img.size
    if sw / sh > w / h:
        bh, bw = sh, sh * w / h
    else:
        bw, bh = sw, sw * h / w
    bw, bh = bw / zoom, bh / zoom
    left = min(max(cx * sw - bw / 2, 0), sw - bw)
    top = min(max(cy * sh - bh / 2, 0), sh - bh)
    return img.resize((w, h), Image.BILINEAR, box=(left, top, left + bw, top + bh))


@lru_cache(maxsize=8)
def shade(w: int, h: int) -> Image.Image:
    """Dark gradient at the bottom (for text) and a little at the top (for the logo)."""
    y = np.linspace(0, 1, h)[:, None]
    alpha = np.clip(np.maximum((y - 0.38) / 0.62, 0) ** 1.3 * 235 + np.maximum(0.16 - y, 0) / 0.16 * 120, 0, 240)
    a = np.repeat(alpha, w, axis=1).astype(np.uint8)
    layer = np.zeros((h, w, 4), np.uint8)
    layer[..., 0], layer[..., 1], layer[..., 2], layer[..., 3] = 13, 18, 29, a
    return Image.fromarray(layer, "RGBA")


def brand_chip(dealer: str, scale: float) -> Image.Image:
    f = font("bold", int(30 * scale))
    initials = "".join(p[0] for p in dealer.split()[:2]).upper() or "CS"
    pad, box = int(14 * scale), int(52 * scale)
    w = box + pad + int(f.getlength(dealer)) + pad * 2
    layer = Image.new("RGBA", (w, box), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((0, 0, box, box), radius=int(14 * scale), fill=COPPER)
    fi = font("black", int(22 * scale))
    d.text((box / 2, box / 2), initials, font=fi, fill="white", anchor="mm")
    d.text((box + pad, box / 2), dealer, font=f, fill=CREAM, anchor="lm")
    return layer


def pill_layer(text: str, size: int, fill=COPPER, color=(255, 255, 255)) -> Image.Image:
    f = font("bold", size)
    w, h = int(f.getlength(text)) + size * 2, int(size * 2.3)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=fill)
    d.text((w / 2, h / 2), text, font=f, fill=color, anchor="mm")
    return layer


def price_text(car: pd.Series, language: str) -> str:
    return COPY.get(language, COPY["English"])["price"].format(price=int(car["price"]))


# ---------- Social post ----------
def render_post(plan: AdPlan, car: pd.Series, brand: Brand, size=(1080, 1350)) -> Image.Image:
    w, h = size
    s = w / 1080
    first = plan.scenes[0]
    img = cover(load_photo(first.photo), w, h, zoom=1.04).convert("RGBA")
    img = Image.alpha_composite(img, shade(w, h))
    m = int(70 * s)
    img.alpha_composite(brand_chip(brand.dealer, s), (m, m))
    cta = pill_layer(plan.cta, int(34 * s))
    price = text_layer(price_text(car, brand.language), "bold", int(44 * s), w - 2 * m, fill=(240, 162, 126))
    name = text_layer(plan.car.upper(), "bold", int(30 * s), w - 2 * m, fill=(220, 213, 200), shadow=False)
    head = text_layer(first.headline, "black", int(96 * s), w - 2 * m)
    y = h - m - cta.height
    img.alpha_composite(cta, (m, y))
    y -= price.height + int(26 * s)
    img.alpha_composite(price, (m, y))
    y -= head.height + int(8 * s)
    img.alpha_composite(head, (m, y))
    y -= int(16 * s)
    ImageDraw.Draw(img).rounded_rectangle((m + 4, y - int(6 * s), m + 4 + int(90 * s), y), radius=3, fill=COPPER)
    y -= name.height + int(14 * s)
    img.alpha_composite(name, (m, y))
    return img.convert("RGB")


# ---------- Animated video ----------
FPS = 30
SCENE_LEN = 3.0
END_LEN = 3.6
FADE = 0.4


class _SceneArt:
    """Everything a scene needs, rendered once; frames only move and fade these layers."""

    def __init__(self, scene: Scene, w: int, h: int, s: float, index: int):
        self.photo = load_photo(scene.photo)
        self.head = text_layer(scene.headline, "black", int(104 * s), int(w - 150 * s))
        self.sub = text_layer(scene.subline, "bold", int(42 * s), int(w - 150 * s), fill=(232, 224, 210))
        # Alternate the camera move: zoom in on even scenes, zoom out and pan on odd ones
        self.zoom = (1.02, 1.14) if index % 2 == 0 else (1.15, 1.04)
        self.pan = (0.47, 0.53) if index % 2 == 0 else (0.55, 0.45)


def _scene_frame(art: _SceneArt, t: float, length: float, w: int, h: int, s: float, chip, n: int, i: int) -> Image.Image:
    p = t / length
    zoom = art.zoom[0] + (art.zoom[1] - art.zoom[0]) * p
    cx = art.pan[0] + (art.pan[1] - art.pan[0]) * p
    frame = cover(art.photo, w, h, zoom=zoom, cx=cx).convert("RGBA")
    frame.alpha_composite(shade(w, h))
    m = int(75 * s)
    d = ImageDraw.Draw(frame)
    # Story-style progress bars at the top
    gap, top = int(10 * s), int(34 * s)
    bw = (w - 2 * m - gap * (n - 1)) / n
    for k in range(n):
        x0 = m + k * (bw + gap)
        d.rounded_rectangle((x0, top, x0 + bw, top + int(6 * s)), radius=3, fill=(255, 255, 255, 70))
        done = 1 if k < i else (p if k == i else 0)
        if done > 0:
            d.rounded_rectangle((x0, top, x0 + bw * done, top + int(6 * s)), radius=3, fill=(255, 255, 255, 230))
    frame.alpha_composite(chip, (m, top + int(30 * s)))
    # Copper bar grows, then the headline slides in, then the subline fades in
    base_y = h - int(150 * s) - art.sub.height - art.head.height
    bar = int(110 * s * ramp(t, 0.15, 0.5))
    if bar > 0:
        d.rounded_rectangle((m + 4, base_y - int(26 * s), m + 4 + bar, base_y - int(18 * s)), radius=4, fill=COPPER)
    k = ramp(t, 0.25, 0.6)
    frame.alpha_composite(faded(art.head, k), (int(m - 70 * s * (1 - k)), base_y))
    k2 = ramp(t, 0.65, 0.5)
    frame.alpha_composite(faded(art.sub, k2), (m, int(base_y + art.head.height + 10 * s + 20 * s * (1 - k2))))
    return frame


class _EndArt:
    def __init__(self, plan: AdPlan, car: pd.Series, brand: Brand, w: int, h: int, s: float, photo: str):
        self.photo = load_photo(photo)
        self.name = text_layer(plan.car, "black", int(92 * s), int(w - 150 * s))
        self.price = text_layer(price_text(car, brand.language), "bold", int(46 * s), int(w - 150 * s),
                                fill=(240, 162, 126))
        self.cta = pill_layer(plan.cta, int(38 * s))
        contact = brand.dealer + (f"  ·  {brand.phone}" if brand.phone else "")
        self.contact = text_layer(contact, "bold", int(34 * s), int(w - 150 * s), fill=(220, 213, 200), shadow=False)
        glow = Image.new("RGB", (w, h), INK)
        g = ImageDraw.Draw(glow)
        g.ellipse((w * 0.2, h * 0.55, w * 1.3, h * 1.25), fill=(92, 46, 34))
        self.bg = glow.filter(ImageFilter.GaussianBlur(int(160 * s))).convert("RGBA")


def _end_frame(art: _EndArt, t: float, w: int, h: int, s: float) -> Image.Image:
    frame = art.bg.copy()
    portrait = h > w
    ph = int(h * (0.5 if portrait else 1.0))
    pw = w if portrait else int(w * 0.55)
    photo = cover(art.photo, pw, ph, zoom=1.08 - 0.06 * min(t / END_LEN, 1)).convert("RGBA")
    # Fade the photo into the background
    mask = np.ones((ph, pw), np.float32)
    if portrait:
        mask *= np.clip((ph - np.arange(ph)) / (ph * 0.35), 0, 1)[:, None]
    else:
        mask *= np.clip((pw - np.arange(pw)) / (pw * 0.35), 0, 1)[None, :]
    photo.putalpha(Image.fromarray((mask * 255 * ramp(t, 0, 0.5)).astype(np.uint8)))
    frame.alpha_composite(photo, (0, 0) if portrait else (w - pw, 0))
    m = int(75 * s)
    x = m
    y = int(h * 0.5) if portrait else int(h * 0.26)
    for layer, start, gap in ((art.name, 0.2, 14), (art.price, 0.45, 40), (art.cta, 0.7, 44), (art.contact, 0.95, 0)):
        k = ramp(t, start, 0.5)
        frame.alpha_composite(faded(layer, k), (x, int(y + 30 * s * (1 - k))))
        y += layer.height + int(gap * s)
    return frame


def _synth_audio(path: Path, total: float, cuts: list[float], sr: int = 44100):
    """A light 120 bpm music bed with whooshes on scene changes and a hit on the final card."""
    n = int(total * sr)
    t = np.arange(n) / sr
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(7)
    beat = 0.5
    end_at = cuts[-1] if cuts else total
    # Kick on every beat, hat on the off-beats
    kick_len = int(0.28 * sr)
    kt = np.arange(kick_len) / sr
    kick = np.sin(2 * np.pi * (45 * kt + 75 * (1 - np.exp(-kt * 30)) / 30)) * np.exp(-kt * 14)
    hat = np.diff(rng.standard_normal(int(0.05 * sr) + 1)).astype(np.float32) * np.exp(-np.arange(int(0.05 * sr)) / sr * 80)
    for b in np.arange(0, total, beat):
        i = int(b * sr)
        seg = kick[: n - i]
        out[i:i + len(seg)] += 0.55 * seg
        j = int((b + beat / 2) * sr)
        if j < n:
            seg = hat[: n - j]
            out[j:j + len(seg)] += 0.06 * seg
    # Soft minor pad that changes chord every 2 bars
    chords = [(110.0, 130.81, 164.81), (87.31, 110.0, 130.81), (98.0, 123.47, 146.83), (82.41, 103.83, 123.47)]
    pad = np.zeros(n, np.float32)
    for c, start in enumerate(np.arange(0, total, 4.0)):
        a, b = int(start * sr), min(n, int((start + 4.0) * sr))
        tt = t[a:b]
        env = np.clip((tt - start) / 0.3, 0, 1) * np.clip((start + 4.0 - tt) / 0.3, 0, 1)
        for f in chords[c % len(chords)]:
            pad[a:b] += (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt)) * env
    out += 0.05 * pad * (0.8 + 0.2 * np.sin(2 * np.pi * 0.25 * t))
    # Whoosh: noise through a sweeping low-pass filter, centred on each cut
    for cut in cuts:
        L = int(0.7 * sr)
        start = int(cut * sr) - L // 2
        if start < 0 or start + L > n:
            continue
        noise = rng.standard_normal(L).astype(np.float32)
        x = np.linspace(0, 1, L)
        coef = 0.02 + 0.25 * np.sin(np.pi * x) ** 2
        y = np.zeros(L, np.float32)
        acc = 0.0
        for k in range(L):
            acc += coef[k] * (noise[k] - acc)
            y[k] = acc
        out[start:start + L] += 0.9 * y * np.sin(np.pi * x) ** 2
    # Final hit: deep boom + bright ping
    i = int(end_at * sr)
    if i < n:
        L = min(n - i, int(1.6 * sr))
        tt = np.arange(L) / sr
        out[i:i + L] += 0.7 * np.sin(2 * np.pi * (38 * tt + 40 * (1 - np.exp(-tt * 8)) / 8)) * np.exp(-tt * 3)
        out[i:i + L] += 0.08 * np.sin(2 * np.pi * 1318.5 * tt) * np.exp(-tt * 5)
    # Fade in/out and normalise
    fade = np.minimum(1, np.minimum(t / 0.3, (total - t) / 0.8)).clip(0, 1)
    out *= fade
    out = out / (np.abs(out).max() or 1) * 0.8
    pcm = (out * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(np.repeat(pcm[:, None], 2, axis=1).tobytes())


def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg  # bundled ffmpeg binary, installed with the requirements
    return imageio_ffmpeg.get_ffmpeg_exe()


def render_video(plan: AdPlan, car: pd.Series, brand: Brand, path: Path, size=(1080, 1920), music: bool = True,
                 progress=None) -> Path:
    w, h = size
    s = min(w, h) / 1080
    scenes = [_SceneArt(sc, w, h, s, i) for i, sc in enumerate(plan.scenes)]
    end_photo = next((sc.photo for sc in plan.scenes if sc.photo not in MOOD), plan.scenes[0].photo)
    end = _EndArt(plan, car, brand, w, h, s, end_photo)
    chip = brand_chip(brand.dealer, s * 0.85)
    n = len(scenes)
    total = n * SCENE_LEN + END_LEN
    cuts = [k * SCENE_LEN for k in range(1, n + 1)]
    frames = int(total * FPS)

    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
           "-r", str(FPS), "-i", "-"]
    part = path.with_name(path.stem + ".part.mp4")  # renamed when finished, so an interrupted render leaves no broken ad.mp4
    wav = path.with_suffix(".wav")
    if music:
        _synth_audio(wav, total, cuts)
        cmd += ["-i", str(wav)]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    cmd += (["-c:a", "aac", "-b:a", "160k", "-shortest"] if music else []) + [str(part)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    def frame_at(tt: float) -> Image.Image:
        i = int(tt // SCENE_LEN)
        if i < n:
            return _scene_frame(scenes[i], tt - i * SCENE_LEN, SCENE_LEN, w, h, s, chip, n, i)
        return _end_frame(end, tt - n * SCENE_LEN, w, h, s)

    try:
        for f in range(frames):
            tt = f / FPS
            img = frame_at(tt)
            # Crossfade into the next shot during the last FADE seconds of each scene
            nxt = (int(tt // SCENE_LEN) + 1) * SCENE_LEN
            if int(tt // SCENE_LEN) < n and nxt - tt < FADE:
                mix = 1 - (nxt - tt) / FADE
                img = Image.blend(img, frame_at(nxt + 0.001), ease(mix))
            proc.stdin.write(img.convert("RGB").tobytes())
            if progress and f % 10 == 0:
                progress(f / frames)
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        if proc.wait() != 0:
            raise RuntimeError(f"ffmpeg failed: {err[-400:]}")
        part.replace(path)
    finally:
        if proc.poll() is None:
            proc.kill()
        wav.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
    if progress:
        progress(1.0)
    return path


# ---------- Campaign files ----------
def new_campaign_dir(plan: AdPlan) -> Path:
    folder = OUT_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{slug(plan.car)}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_plan(folder: Path, plan: AdPlan, request: str, note: str):
    meta = {"request": request, "created": f"{datetime.now():%Y-%m-%d %H:%M}", "note": note, **plan.model_dump()}
    (folder / "plan.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    caption = plan.caption + "\n\n" + " ".join("#" + t for t in plan.hashtags)
    (folder / "caption.txt").write_text(caption, encoding="utf-8")


def list_campaigns(limit: int = 12) -> list[dict]:
    if not OUT_DIR.exists():
        return []
    out = []
    for folder in sorted(OUT_DIR.iterdir(), reverse=True):
        meta_file = folder / "plan.json"
        if folder.is_dir() and meta_file.exists():
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            meta["folder"] = folder
            out.append(meta)
        if len(out) >= limit:
            break
    return out

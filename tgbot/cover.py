"""Рекламная обложка 1080×810 для Instagram по макету агентства."""

from __future__ import annotations

import io
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageDraw, ImageFont

from listings.models import Listing, usd_to_kgs

from .fields import format_kgs, format_usd

WIDTH = 1080
HEIGHT = 810
MARGIN = 280
TEXT_WIDTH = 720
OVERLAY_ALPHA = int(255 * 0.40)
LOGO_SIZE = 68

WHITE = (255, 255, 255, 255)
YELLOW = (254, 208, 58, 255)
INK = (20, 20, 20, 255)

FONT_BOLD = Path(settings.BASE_DIR) / 'static' / 'fonts' / 'Montserrat-Bold.ttf'
FONT_REGULAR = Path(settings.BASE_DIR) / 'static' / 'fonts' / 'Montserrat-Regular.ttf'
LOGO_PATH = Path(settings.BASE_DIR) / 'static' / 'img' / 'brand' / 'logo-mark.png'

STATUS = 'Продается'


class CoverError(Exception):
    """Обложку собрать нельзя; текст показывается сотруднику."""


def title_lines(rooms: int | None, kind: str) -> list[str]:
    if kind == Listing.KIND_COMMERCIAL:
        return ['КОММЕРЧЕСКОЕ', 'ПОМЕЩЕНИЕ']
    if kind == Listing.KIND_LAND:
        return ['ЗЕМЕЛЬНЫЙ', 'УЧАСТОК']
    noun = 'ДОМ' if kind == Listing.KIND_HOUSE else 'КВАРТИРА'
    if rooms:
        return [f'{rooms}-КОМ.', noun]
    return [noun]


def cover_text(*, rooms, kind, address, area, price_usd, price_kgs) -> dict:
    return {
        'title': title_lines(rooms, kind),
        'status': STATUS,
        'address': (address or '').strip(),
        'area': f'{area} м²',
        'price_usd': format_usd(price_usd),
        'price_kgs': format_kgs(price_kgs),
    }


def cover_text_for_listing(listing: Listing) -> dict:
    kgs = usd_to_kgs(listing.price_usd)
    if not kgs:
        raise CoverError('Не задан курс доллара. Укажите его в админке: Каталог → Курс доллара.')
    return cover_text(
        rooms=listing.rooms,
        kind=listing.object_kind or Listing.KIND_APARTMENT,
        address=listing.address,
        area=listing.area,
        price_usd=listing.price_usd,
        price_kgs=kgs,
    )


def render_listing_cover(listing: Listing, photo: bytes) -> bytes:
    text = cover_text_for_listing(listing)
    return render_cover(photo, text)


def render_cover(photo: bytes, text: dict) -> bytes:
    try:
        font_title = _font(FONT_BOLD, 58)
        font_status = _font(FONT_REGULAR, 40)
        font_address = _font(FONT_REGULAR, 40)
        font_area = _font(FONT_REGULAR, 40)
        font_price = _font(FONT_BOLD, 56)
        font_kgs = _font(FONT_REGULAR, 38)
    except OSError as e:
        raise CoverError('Не найден шрифт обложки.') from e

    base = _cover_photo(photo).convert('RGBA')
    shade = Image.new('RGBA', (WIDTH, HEIGHT), (0, 0, 0, OVERLAY_ALPHA))
    image = Image.alpha_composite(base, shade)
    draw = ImageDraw.Draw(image)

    y = 87
    logo = _logo()
    if logo is not None:
        image.paste(logo, (MARGIN + 5, y), logo)

    y = 168
    for line in text['title']:
        draw.text((MARGIN, y), line, font=font_title, fill=WHITE)
        y += 56
    y += 8
    draw.text((MARGIN, y), text['status'], font=font_status, fill=YELLOW)

    address_lines = _address_lines(text['address'], font_address, TEXT_WIDTH)
    y += 168 if len(address_lines) < 2 else 134
    for line in address_lines:
        draw.text((MARGIN, y), line, font=font_address, fill=WHITE)
        y += 48
    if address_lines:
        y += 6
    draw.text((MARGIN, y), text['area'], font=font_area, fill=WHITE)
    y += 50

    price = text['price_usd']
    text_width = font_price.getlength(price)
    pad_x = 22
    badge_h = 84
    box = [MARGIN - pad_x, y, MARGIN + text_width + pad_x, y + badge_h]
    draw.rounded_rectangle(box, radius=28, fill=YELLOW)
    price_box = draw.textbbox((0, 0), price, font=font_price)
    price_h = price_box[3] - price_box[1]
    draw.text((MARGIN, y + (badge_h - price_h) / 2 - price_box[1]), price, font=font_price, fill=INK)
    y = box[3] + 16
    draw.text((MARGIN, y), text['price_kgs'], font=font_kgs, fill=WHITE)

    out = io.BytesIO()
    image.convert('RGB').save(out, format='JPEG', quality=92, optimize=True)
    return out.getvalue()


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size=size)


def _logo():
    if not LOGO_PATH.is_file():
        return None
    logo = Image.open(LOGO_PATH).convert('RGBA')
    bbox = logo.getbbox()
    if bbox:
        logo = logo.crop(bbox)
    logo.thumbnail((LOGO_SIZE, LOGO_SIZE), Image.Resampling.LANCZOS)
    return logo


def _cover_photo(photo: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(photo))
        image.load()
    except Exception as e:
        raise CoverError('Фото фасада не читается. Отправьте другое изображение.') from e
    image = image.convert('RGB')
    scale = max(WIDTH / image.width, HEIGHT / image.height)
    resized = image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - WIDTH) // 2
    top = (resized.height - HEIGHT) // 2
    return resized.crop((left, top, left + WIDTH, top + HEIGHT))


def _address_lines(address: str, font, max_width: int) -> list[str]:
    raw = ' '.join((address or '').split())
    if not raw:
        return []
    chunks = [part.strip() for part in raw.split(',') if part.strip()]
    if len(chunks) >= 2 and font.getlength(chunks[0]) <= max_width:
        second = ', '.join(chunks[1:])
        return [chunks[0], *_wrap(second, font, max_width, limit=1)]
    return _wrap(raw, font, max_width, limit=2)


def _wrap(text: str, font, max_width: int, limit: int) -> list[str]:
    lines, current = [], ''
    for word in text.split():
        trial = word if not current else f'{current} {word}'
        if font.getlength(trial) <= max_width:
            current = trial
            continue
        if current:
            lines.append(current)
            if len(lines) == limit:
                return lines
        current = word
    if current and len(lines) < limit:
        lines.append(current)
    return lines

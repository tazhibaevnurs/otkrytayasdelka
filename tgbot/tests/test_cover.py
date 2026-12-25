"""Обложка Instagram: тексты по макету и файл 1080×810."""
import io

from django.core.cache import cache
from django.test import TestCase
from PIL import Image

from listings.models import CurrencyRate, Listing
from tgbot.cover import CoverError, cover_text, cover_text_for_listing, render_cover, render_listing_cover


def _photo():
    buf = io.BytesIO()
    Image.new('RGB', (1600, 900), (40, 90, 140)).save(buf, format='JPEG')
    return buf.getvalue()


class CoverTextTests(TestCase):
    def test_apartment_title_and_money(self):
        text = cover_text(
            rooms=2, kind=Listing.KIND_APARTMENT, address='ЖК Da Vinci, мкр. Асанбай',
            area=85, price_usd=110000, price_kgs=9600000,
        )
        self.assertEqual(text['title'], ['2-КОМ.', 'КВАРТИРА'])
        self.assertEqual(text['status'], 'Продается')
        self.assertEqual(text['area'], '85 м²')
        self.assertEqual(text['price_usd'], '110 000 $')
        self.assertEqual(text['price_kgs'], '9 600 000 сом')

    def test_commercial_title_has_no_room_count(self):
        text = cover_text(
            rooms=1, kind=Listing.KIND_COMMERCIAL, address='Токтогула / Тимирязева',
            area=239, price_usd=440000, price_kgs=38500000,
        )
        self.assertEqual(text['title'], ['КОММЕРЧЕСКОЕ', 'ПОМЕЩЕНИЕ'])
        self.assertNotIn('КОМ.', ' '.join(text['title']))

    def test_house_title(self):
        text = cover_text(
            rooms=4, kind=Listing.KIND_HOUSE, address='Новопавловка',
            area=103, price_usd=175000, price_kgs=15312500,
        )
        self.assertEqual(text['title'], ['4-КОМ.', 'ДОМ'])

    def test_rate_from_admin_rounds_to_whole_som(self):
        cache.clear()
        CurrencyRate.objects.create(usd_to_kgs='87.5')
        listing = Listing(
            title='Дом', address='Новопавловка', price_usd=175000,
            rooms=4, area=103, object_kind=Listing.KIND_HOUSE,
        )
        text = cover_text_for_listing(listing)
        self.assertEqual(text['price_kgs'], '15 312 500 сом')

    def test_missing_rate_is_an_error(self):
        cache.clear()
        CurrencyRate.objects.all().delete()
        listing = Listing(title='Дом', address='Новопавловка', price_usd=175000, rooms=4, area=103)
        with self.assertRaises(CoverError):
            cover_text_for_listing(listing)


class CoverRenderTests(TestCase):
    def test_jpeg_is_1080x810_and_has_yellow_price_badge(self):
        text = cover_text(
            rooms=2, kind=Listing.KIND_APARTMENT, address='ЖК Da Vinci, мкр. Асанбай',
            area=85, price_usd=110000, price_kgs=9600000,
        )
        jpeg = render_cover(_photo(), text)
        image = Image.open(io.BytesIO(jpeg))
        self.assertEqual(image.format, 'JPEG')
        self.assertEqual(image.size, (1080, 810))
        self.assertTrue(_has_yellow(image))
        self.assertGreaterEqual(_title_left(image), 260)
        self.assertLess(_title_left(image), 310)

    def test_listing_render_uses_saved_facade(self):
        cache.clear()
        CurrencyRate.objects.create(usd_to_kgs='87.5')
        listing = Listing(
            title='Квартира', address='мкр. Асанбай', price_usd=91000,
            rooms=2, area=67, object_kind=Listing.KIND_APARTMENT,
        )
        jpeg = render_listing_cover(listing, _photo())
        image = Image.open(io.BytesIO(jpeg))
        self.assertEqual(image.size, (1080, 810))


def _has_yellow(image: Image.Image) -> bool:
    pixels = image.convert('RGB').getdata()
    step = max(1, len(pixels) // 20000)
    for pixel in list(pixels)[::step]:
        red, green, blue = pixel
        if red > 230 and 170 < green < 230 and blue < 90:
            return True
    return False


def _title_left(image: Image.Image) -> int:
    pixels = image.convert('RGB').load()
    width, height = image.size
    for x in range(width):
        for y in range(160, min(height, 320)):
            red, green, blue = pixels[x, y]
            if red > 230 and green > 230 and blue > 230:
                return x
    return width

"""Обложка Instagram показывается на сайте вместе с исходными фото."""
import io

from django.core.files.base import ContentFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from listings.catalog_images import listing_card_image_url
from listings.models import Listing, ListingImage


def _jpeg(color):
    buf = io.BytesIO()
    Image.new('RGB', (40, 30), color).save(buf, format='JPEG')
    return buf.getvalue()


@override_settings(ALLOWED_HOSTS=['testserver', 'localhost', '127.0.0.1'])
class CoverOnSiteTests(TestCase):
    def setUp(self):
        self.listing = Listing.objects.create(
            title='2-комнатная квартира',
            address='мкр. Асанбай, Датка 211',
            price='91 000 $',
            price_usd=91000,
            rooms=2,
            area=67,
        )
        self.listing.image.save('facade.jpg', ContentFile(_jpeg((20, 30, 40))), save=True)
        extra = ListingImage(listing=self.listing, order=1)
        extra.image.save('room.jpg', ContentFile(_jpeg((50, 60, 70))), save=True)

    def test_cover_leads_gallery_and_catalog_card(self):
        self.listing.instagram_cover.save('cover.jpg', ContentFile(_jpeg((254, 208, 58))), save=True)
        request = RequestFactory().get('/')
        urls = self.listing.get_gallery_images(request)
        self.assertEqual(len(urls), 3)
        self.assertIn('/listings/instagram/', urls[0])
        self.assertIn('facade', urls[1])
        self.assertIn('room', urls[2])
        self.assertEqual(listing_card_image_url(self.listing), self.listing.instagram_cover.url)
        self.assertEqual(self.listing.image_display_url, self.listing.instagram_cover.url)

        response = self.client.get(reverse('listing_detail', kwargs={'public_uuid': self.listing.public_uuid}))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        cover_at = html.find('/listings/instagram/')
        facade_at = html.find('facade')
        self.assertGreater(cover_at, -1)
        self.assertLess(cover_at, facade_at)

    def test_without_cover_site_keeps_facade(self):
        request = RequestFactory().get('/')
        urls = self.listing.get_gallery_images(request)
        self.assertEqual(len(urls), 2)
        self.assertIn('facade', urls[0])
        self.assertNotEqual(listing_card_image_url(self.listing), '')
        self.assertNotIn('instagram', listing_card_image_url(self.listing))

"""Клиент Instagram и сборка поста без сети."""
import io
import json
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from PIL import Image

from listings.models import Listing, ListingImage
from tgbot.instagram_api import InstagramClient, InstagramError
from tgbot.instagram_publish import build_caption, publish_instagram, replace_instagram_post
from tgbot.models import TelegramEmployee


class FakeInstagram:
    def __init__(self):
        self.images = []
        self.carousels = []
        self.deleted = []
        self.fail_delete = False
        self.fail_publish = False

    def create_image(self, image_url, caption='', is_carousel_item=False):
        self.images.append({'url': image_url, 'caption': caption, 'item': is_carousel_item})
        return f'img-{len(self.images)}'

    def create_carousel(self, children, caption):
        self.carousels.append({'children': list(children), 'caption': caption})
        return 'carousel-1'

    def wait_ready(self, container_id):
        return None

    def publish(self, creation_id):
        if self.fail_publish:
            raise InstagramError('сервер Instagram недоступен')
        return 'media-1'

    def permalink(self, media_id):
        return f'https://instagram.com/p/{media_id}/'

    def delete_media(self, media_id):
        if self.fail_delete:
            raise InstagramError('пост не удалился')
        self.deleted.append(media_id)


def _jpeg():
    buf = io.BytesIO()
    Image.new('RGB', (20, 20), (10, 20, 30)).save(buf, format='JPEG')
    return buf.getvalue()


@override_settings(SITE_URL='https://example.kg')
class PublishInstagramTests(TestCase):
    def setUp(self):
        self.employee = TelegramEmployee.objects.create(telegram_id=7, full_name='Наргиза')
        self.listing = Listing.objects.create(
            title='Квартира', address='мкр. Асанбай', price_usd=91000, price='91 000 $',
            rooms=2, area=67, description='Срочно!\n\nЗвоните вечером.',
            realtor_name='Наргиза', realtor_phone='0509 349 199',
            telegram_author=self.employee,
        )
        self.listing.instagram_cover.save('cover.jpg', ContentFile(_jpeg()), save=True)
        self.client = FakeInstagram()

    def test_single_photo_post_saves_permalink(self):
        url = publish_instagram(self.client, self.listing)
        self.listing.refresh_from_db()
        self.assertEqual(url, 'https://instagram.com/p/media-1/')
        self.assertEqual(self.listing.instagram_media_id, 'media-1')
        self.assertEqual(self.listing.instagram_url, url)
        self.assertEqual(len(self.client.images), 1)
        self.assertFalse(self.client.images[0]['item'])
        self.assertIn('/media/listings/instagram/', self.client.images[0]['url'])
        self.assertIn('Срочно!', self.client.images[0]['caption'])
        self.assertIn('Наргиза, 0509 349 199', self.client.images[0]['caption'])
        self.assertEqual(self.client.carousels, [])

    def test_gallery_becomes_carousel_with_cover_first(self):
        extra = ListingImage(listing=self.listing, order=1)
        extra.image.save('room.jpg', ContentFile(_jpeg()), save=True)
        publish_instagram(self.client, self.listing)
        self.assertEqual(len(self.client.images), 2)
        self.assertTrue(all(item['item'] for item in self.client.images))
        self.assertIn('instagram', self.client.images[0]['url'])
        self.assertIn('gallery', self.client.images[1]['url'])
        self.assertEqual(self.client.carousels[0]['children'], ['img-1', 'img-2'])

    def test_caption_is_cut_to_instagram_limit(self):
        self.listing.description = 'А' * 3000
        text = build_caption(self.listing)
        self.assertEqual(len(text), 2200)
        self.assertTrue(text.endswith('…'))

    def test_replace_deletes_old_post_before_creating_new(self):
        self.listing.instagram_media_id = 'old-1'
        self.listing.instagram_url = 'https://instagram.com/p/old-1/'
        self.listing.save()
        url = replace_instagram_post(self.client, self.listing)
        self.assertEqual(self.client.deleted, ['old-1'])
        self.assertEqual(url, 'https://instagram.com/p/media-1/')

    def test_failed_delete_does_not_create_a_new_post(self):
        self.listing.instagram_media_id = 'old-1'
        self.listing.save()
        self.client.fail_delete = True
        with self.assertRaises(InstagramError) as caught:
            replace_instagram_post(self.client, self.listing)
        self.assertIn('Новый не создавался', str(caught.exception))
        self.assertEqual(self.client.images, [])
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.instagram_media_id, 'old-1')

    def test_failed_publish_after_delete_says_the_old_post_is_gone(self):
        self.listing.instagram_media_id = 'old-1'
        self.listing.save()
        self.client.fail_publish = True
        with self.assertRaises(InstagramError) as caught:
            replace_instagram_post(self.client, self.listing)
        self.assertIn('Старый пост удалён', str(caught.exception))
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.instagram_media_id, '')


class InstagramClientTests(TestCase):
    def test_http_error_does_not_include_the_token(self):
        client = InstagramClient('secret-token', '1789')
        payload = json.dumps({'error': {'message': 'Invalid parameter'}}).encode()

        error = urllib_error(payload)
        with patch('tgbot.instagram_api.urllib.request.urlopen', side_effect=error):
            with self.assertRaises(InstagramError) as caught:
                client.create_image('https://example.kg/a.jpg', caption='текст')
        self.assertIn('Invalid parameter', str(caught.exception))
        self.assertNotIn('secret-token', str(caught.exception))

    def test_delete_of_missing_post_is_success(self):
        client = InstagramClient('secret-token', '1789')
        payload = json.dumps({'error': {'message': "Object with ID '1' does not exist"}}).encode()
        with patch('tgbot.instagram_api.urllib.request.urlopen', side_effect=urllib_error(payload)):
            client.delete_media('1')


def urllib_error(payload: bytes):
    import urllib.error
    return urllib.error.HTTPError(
        url='https://graph.facebook.com/v21.0/1789/media',
        code=400,
        msg='Bad Request',
        hdrs=None,
        fp=io.BytesIO(payload),
    )

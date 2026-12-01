"""Сборка карусели Instagram из карточки объекта."""

from __future__ import annotations

from django.conf import settings

from listings.models import Listing

from .instagram_api import InstagramError

CAPTION_LIMIT = 2200


def public_media_url(path: str) -> str:
    if path.startswith('http://') or path.startswith('https://'):
        return path
    if not path.startswith('/'):
        path = '/' + path
    return settings.SITE_URL.rstrip('/') + path


def build_caption(listing: Listing) -> str:
    chunks = []
    if listing.description and listing.description.strip():
        chunks.append(listing.description.strip())
    contact = ', '.join(part for part in (listing.realtor_name, listing.realtor_phone) if part)
    if contact:
        chunks.append(contact)
    text = '\n\n'.join(chunks)
    if len(text) > CAPTION_LIMIT:
        text = text[:CAPTION_LIMIT - 1].rstrip() + '…'
    return text


def publish_instagram(client, listing: Listing) -> str:
    """Публикует обложку и галерею. Возвращает ссылку на пост и пишет её в карточку."""
    if not listing.instagram_cover:
        raise InstagramError('Сначала соберите обложку.')
    caption = build_caption(listing)
    cover_url = public_media_url(listing.instagram_cover.url)
    gallery = [
        public_media_url(image.image.url)
        for image in listing.listingimage_set.order_by('order')
        if image.image
    ][:9]

    if gallery:
        children = [client.create_image(cover_url, is_carousel_item=True)]
        children += [client.create_image(url, is_carousel_item=True) for url in gallery]
        for child in children:
            client.wait_ready(child)
        container = client.create_carousel(children, caption)
    else:
        container = client.create_image(cover_url, caption=caption)
    client.wait_ready(container)
    media_id = client.publish(container)
    permalink = client.permalink(media_id)
    listing.instagram_media_id = media_id
    listing.instagram_url = permalink
    listing.save(update_fields=['instagram_media_id', 'instagram_url', 'updated_at'])
    return permalink


def replace_instagram_post(client, listing: Listing) -> str:
    """Удаляет прежний пост и создаёт новый. Если новый не создался, это сказано явно."""
    old = listing.instagram_media_id
    if old:
        try:
            client.delete_media(old)
        except InstagramError as e:
            raise InstagramError(f'Не удалось удалить старый пост: {e}. Новый не создавался.') from None
        listing.instagram_media_id = ''
        listing.instagram_url = ''
        listing.save(update_fields=['instagram_media_id', 'instagram_url', 'updated_at'])
    try:
        return publish_instagram(client, listing)
    except InstagramError as e:
        if old:
            raise InstagramError(f'Старый пост удалён, новый не создан: {e}') from None
        raise

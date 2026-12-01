"""Клиент Instagram Graph API. Токен не пишется в логи и в текст ошибок."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

GRAPH = 'https://graph.facebook.com/v21.0'


class InstagramError(Exception):
    """Instagram не принял операцию; текст можно показать сотруднику."""


class InstagramClient:
    def __init__(self, token: str, user_id: str, timeout: int = 30):
        if not token or not user_id:
            raise ValueError('Не заданы INSTAGRAM_ACCESS_TOKEN и INSTAGRAM_USER_ID')
        self._token = token
        self.user_id = user_id
        self._timeout = timeout

    def create_image(self, image_url: str, caption: str = '', is_carousel_item: bool = False) -> str:
        params = {'image_url': image_url}
        if is_carousel_item:
            params['is_carousel_item'] = 'true'
        elif caption:
            params['caption'] = caption
        return self._post(f'{self.user_id}/media', params)['id']

    def create_carousel(self, children: list[str], caption: str) -> str:
        return self._post(f'{self.user_id}/media', {
            'media_type': 'CAROUSEL',
            'children': ','.join(children),
            'caption': caption,
        })['id']

    def wait_ready(self, container_id: str, attempts: int = 10) -> None:
        for attempt in range(attempts):
            result = self._get(container_id, {'fields': 'status_code,status'})
            code = result.get('status_code')
            if code == 'FINISHED':
                return
            if code in ('ERROR', 'EXPIRED'):
                raise InstagramError(result.get('status') or 'Instagram не обработал изображение.')
            if attempt < attempts - 1:
                time.sleep(1)
        raise InstagramError('Instagram не успел обработать изображение.')

    def publish(self, creation_id: str) -> str:
        return self._post(f'{self.user_id}/media_publish', {'creation_id': creation_id})['id']

    def permalink(self, media_id: str) -> str:
        return self._get(media_id, {'fields': 'permalink'}).get('permalink') or ''

    def delete_media(self, media_id: str) -> None:
        try:
            result = self._delete(media_id)
        except InstagramError as e:
            # Повтор после сбоя записи: пост уже снят, Instagram отвечает, что объекта нет.
            if 'does not exist' in str(e).lower():
                return
            raise
        if result.get('success') is False:
            raise InstagramError('Instagram не подтвердил удаление поста.')

    def _post(self, path: str, params: dict) -> dict:
        return self._request('POST', path, params)

    def _get(self, path: str, params: dict) -> dict:
        return self._request('GET', path, params)

    def _delete(self, path: str) -> dict:
        return self._request('DELETE', path, {})

    def _request(self, method: str, path: str, params: dict) -> dict:
        query = dict(params)
        query['access_token'] = self._token
        encoded = urllib.parse.urlencode(query).encode('utf-8')
        url = f'{GRAPH}/{path}'
        if method == 'POST':
            request = urllib.request.Request(url, data=encoded)
        else:
            request = urllib.request.Request(f'{url}?{encoded.decode()}', method=method)
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                body = json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read().decode('utf-8'))
            except Exception:
                raise InstagramError(f'Instagram ответил HTTP {e.code}.') from None
            raise self._error(body) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise InstagramError('Нет связи с Instagram.') from None
        if isinstance(body, dict) and body.get('error'):
            raise self._error(body)
        return body

    @staticmethod
    def _error(body: dict) -> InstagramError:
        message = (body.get('error') or {}).get('message') or 'ошибка Instagram'
        return InstagramError(message)

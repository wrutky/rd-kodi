"""Pair directly with Comet using its Kodi setup protocol."""
import json
import re
import time
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import Request

import xbmc
import xbmcgui
from transport import open_url

HOST = 'https://comet.feels.legal'


def read(request):
    with open_url(request, timeout=9) as response:
        payload = json.loads(response.read(65536))
    if not isinstance(payload, dict):
        raise ValueError()
    return payload


def pair():
    setup = read(Request(HOST + '/kodi/generate_setup_code', data=b'{"secret_string":""}',
                         headers={'Content-Type': 'application/json'}))
    code = setup.get('code')
    lifetime = setup.get('expires_in')
    if not isinstance(code, str) or not re.fullmatch('[a-zA-Z0-9]{6,12}', code):
        raise ValueError()
    if type(lifetime) is not int or not 0 < lifetime <= 600:
        raise ValueError()
    monitor = xbmc.Monitor()
    progress = xbmcgui.DialogProgress()
    deadline = time.monotonic() + lifetime
    progress.create('Comet  ·  ' + code, 'Open ' + HOST + '/configure on your phone.[CR]'
                    'Configure Real-Debrid, then choose Setup Kodi.[CR]Enter this code  ·  ' + code)
    try:
        while time.monotonic() < deadline:
            for _ in range(12):
                if progress.iscanceled() or monitor.waitForAbort(0.25):
                    return None
            left = deadline - time.monotonic()
            if left <= 0:
                break
            progress.update(int(100 * (1 - left / lifetime)))
            try:
                result = read(HOST + '/kodi/get_manifest/' + code)
            except HTTPError as error:
                if error.code == 404:
                    continue
                raise
            if progress.iscanceled():
                return None
            secret = result.get('secret_string')
            prefix = result.get('stremio_api_prefix', setup.get('stremio_api_prefix', ''))
            if not isinstance(secret, str) or not isinstance(prefix, str):
                raise ValueError()
            if not secret.strip():
                return ''
            if not re.fullmatch(r'[A-Za-z0-9_+=%-]+', secret) or not re.fullmatch(r'[\w/-]*', prefix):
                raise ValueError()
            return '/'.join(filter(None, (HOST, prefix.strip('/'), secret)))
        raise TimeoutError()
    finally:
        progress.close()


def connect(addon, dialog):
    if not xbmcgui.Dialog().yesno('Pair Comet directly',
            'Use comet.feels.legal for Adults and Czech searches? This sends title and episode IDs '
            'to Comet and saves its private configuration in plain text in Kodi settings.'):
        return
    try:
        url = pair()
    except TimeoutError:
        dialog.ok('Comet', 'Setup timed out. Start again for a new code.')
        return
    except (OSError, HTTPException, ValueError):
        dialog.ok('Comet', 'Could not pair with comet.feels.legal. Try again or use Enter private manifest URL.')
        return
    if url is None:
        return
    if not url:
        dialog.ok('Comet', 'Comet returned an empty configuration. Select Real-Debrid and finish connecting '
                  'your account on the phone before pressing Setup Kodi. Then pair again with a new code.')
        return
    addon.setSetting('provider_comet', url)
    if addon.getSetting('provider_comet') == url:
        dialog.ok('Comet', 'Paired in RD Stream. Open a movie or episode to check for Comet sources.')
    else:
        dialog.ok('Comet', 'Kodi could not save the Comet configuration. Check your device storage.')

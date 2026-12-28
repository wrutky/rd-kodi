"""Phone pairing for Comet and MediaFusion."""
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
MEDIA = 'https://mediafusion.elfhosted.com'


def read(request):
    with open_url(request, timeout=9) as response:
        payload = json.loads(response.read(65536))
    if not isinstance(payload, dict):
        raise ValueError()
    if payload.get('status_code') in (401, 403, 404, 429):
        raise HTTPError('', payload['status_code'], 'Provider error', {}, None)
    return payload


def pair(name='Comet', host=HOST, api_key=''):
    media = name == 'MediaFusion'
    start = '/api/v1/kodi/generate-setup-code' if media else '/kodi/generate_setup_code'
    poll = '/api/v1/kodi/get-manifest/' if media else '/kodi/get_manifest/'
    page = '/app/configure' if media else '/configure'
    action = 'Link Kodi' if media else 'Setup Kodi'
    request = Request(host + start, data=b'""' if media else b'{"secret_string":""}',
                      headers={'Content-Type': 'application/json'})
    if media and api_key:
        request.add_unredirected_header('X-API-Key', api_key)
    setup = read(request)
    code = setup.get('code')
    lifetime = setup.get('expires_in')
    if not isinstance(code, str) or not re.fullmatch('[a-zA-Z0-9]{6,12}', code):
        raise ValueError()
    if type(lifetime) is not int or not 0 < lifetime <= 600:
        raise ValueError()
    monitor = xbmc.Monitor()
    progress = xbmcgui.DialogProgress()
    deadline = time.monotonic() + lifetime
    progress.create(name + '  ·  ' + code, 'Open ' + host + page + ' on your phone.[CR]'
                    'Configure Real-Debrid, then choose ' + action + '.[CR]Enter this code  ·  ' + code)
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
                result = read(host + poll + code)
            except HTTPError as error:
                if error.code == 404:
                    continue
                raise
            if progress.iscanceled():
                return None
            secret = result.get('secret_string')
            prefix = '' if media else result.get('stremio_api_prefix', setup.get('stremio_api_prefix', ''))
            if not isinstance(secret, str) or not isinstance(prefix, str):
                raise ValueError()
            if not secret.strip():
                return ''
            if not re.fullmatch(r'[A-Za-z0-9_+=%-][A-Za-z0-9_+=%.-]*', secret) or not re.fullmatch(r'[\w/-]*', prefix):
                raise ValueError()
            return '/'.join(filter(None, (host, prefix.strip('/'), secret)))
        raise TimeoutError()
    finally:
        progress.close()


def connect(addon, dialog, name='Comet'):
    """Return 'manifest' only when the user explicitly selects that fallback."""
    media = name == 'MediaFusion'
    host = MEDIA if media else HOST
    if media:
        selection = dialog.select(name, ['MediaFusion · ElfHosted', 'Other trusted HTTPS server'])
        if selection < 0:
            return
        if selection == 1:
            from providers import valid
            from urllib.parse import urlsplit
            host = xbmcgui.Dialog().input('MediaFusion HTTPS server').strip().rstrip('/')
            if not host:
                return
            if not valid(host) or urlsplit(host).path:
                dialog.ok(name, 'Enter only the HTTPS server address without a path.')
                return
    if not xbmcgui.Dialog().yesno('Pair ' + name + ' directly',
            'Use ' + host + ' for Adults and Czech searches? This sends title and episode IDs '
            'to the server and saves its private configuration in plain text in Kodi settings.'):
        return
    api_key = ''
    while True:
        try:
            url = pair(name, host, api_key)
            break
        except HTTPError as error:
            if media and error.code in (401, 403) and not api_key:
                choice = dialog.select(name, ['Enter private manifest URL', 'Enter MediaFusion server API key'],
                                       'Server requires authentication · Never enter a Real-Debrid key here')
                if choice == 0:
                    return 'manifest'
                if choice != 1:
                    return
                api_key = xbmcgui.Dialog().input('MediaFusion server key only · ' + host,
                                                option=xbmcgui.ALPHANUM_HIDE_INPUT).strip()
                if not api_key:
                    return
                continue
            if error.code == 429:
                dialog.ok(name, 'Too many requests. Wait a few minutes before trying again.')
            elif error.code in (401, 403):
                dialog.ok(name, 'Server denied access. Check your server key or use a private manifest URL.')
            else:
                dialog.ok(name, 'Server could not complete pairing. Try Enter private manifest URL.')
            return
        except TimeoutError:
            dialog.ok(name, 'Setup timed out. Start again for a new code.')
            return
        except (OSError, HTTPException, ValueError):
            dialog.ok(name, 'Could not pair. Try again or use Enter private manifest URL.')
            return
    if url is None:
        return
    if not url:
        dialog.ok(name, 'Empty configuration. Connect Real-Debrid on your phone before linking Kodi. '
                  'Then pair again with a new code.')
        return
    key = 'provider_' + name.lower()
    addon.setSetting(key, url)
    if addon.getSetting(key) == url:
        dialog.ok(name, 'Paired in RD Stream. Open a movie or episode to check for ' + name + ' sources.')
    else:
        dialog.ok(name, 'Kodi could not save the configuration. Check your device storage.')

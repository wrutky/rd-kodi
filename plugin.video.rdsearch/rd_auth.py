import json
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from transport import open_url as urlopen

import xbmc
import xbmcgui

BASE = 'https://api.real-debrid.com/oauth/v2/'
PUBLIC_ID = 'X245A4XAIBGVM'


def request(path, **fields):
    encoded = urlencode(fields)
    if path == 'token':
        url, body = BASE + path, encoded.encode()
    else:
        url, body = BASE + path + '?' + encoded, None
    with urlopen(url, body, timeout=15) as response:
        return json.load(response)


def exchange(addon, credentials, code):
    client = {k: credentials[k] for k in ('client_id', 'client_secret')}
    try:
        reply = request('token', **client, code=code,
                        grant_type='http://oauth.net/grant_type/device/1.0')
    except HTTPError as error:
        if error.code in (400, 401, 403):
            raise RuntimeError('Authorization expired or rejected. Choose Sign in again.')
        raise
    client.update(access=reply['access_token'], refresh=reply['refresh_token'],
                  expires=time.time() + int(reply['expires_in']))
    addon.setSetting('oauth', json.dumps(client))
    return client['access']


def token(addon):
    saved = addon.getSetting('oauth')
    if not saved:
        return addon.getSetting('token').strip()
    session = json.loads(saved)
    if time.time() + 90 >= session['expires']:
        return exchange(addon, session, session['refresh'])
    return session['access']


def authorize(addon):
    device = request('device/code', client_id=PUBLIC_ID, new_credentials='yes')
    lifetime = int(device['expires_in'])
    interval = max(1, int(device['interval']))
    deadline = time.monotonic() + lifetime
    monitor = xbmc.Monitor()
    progress = xbmcgui.DialogProgress()
    progress.create('Sign in to Real-Debrid',
                    'Visit https://real-debrid.com/device[CR]Enter code [B]{}[/B] and approve access.'.format(device['user_code']))
    try:
        while time.monotonic() < deadline:
            for _ in range(interval * 4):
                if progress.iscanceled() or monitor.waitForAbort(0.25):
                    return None
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError('Code expired. Choose Sign in for a new code.')
                progress.update(int(100 * (1 - remaining / lifetime)))
            try:
                result = request('device/credentials', client_id=PUBLIC_ID, code=device['device_code'])
            except HTTPError as error:
                if error.code != 403:
                    raise
                continue
            if result.get('client_secret'):
                access = exchange(addon, result, device['device_code'])
                addon.setSetting('token', '')
                return access
        raise RuntimeError('Code expired. Choose Sign in for a new code.')
    finally:
        progress.close()

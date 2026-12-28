"""Per-title RD Cast choices for the Czech profile. Never persist Cast URLs."""
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError

import xbmcgui

from controls import language_name
from transport import open_url

ORIGIN = 'https://debridmediamanager.com'


def czech(value):
    tag = str(value or '').strip().casefold().replace('_', '-')
    return tag in ('czech', 'čeština', 'česky') or tag.split('-')[0] in ('cs', 'ces', 'cze')


def rank(code):
    if czech(code):
        return 0
    if str(code).lower().replace('_', '-').split('-')[0] in ('en', 'eng', 'english'):
        return 1
    return 2


def linked_endpoint():
    import xbmcaddon
    try:
        link = json.loads(xbmcaddon.Addon('plugin.video.dmm').getSetting('link') or '{}')
        for account in link.get('accounts') or []:
            if account.get('service') != 'rd':
                continue
            url = account.get('addon', '').rstrip('/')
            if url.startswith('/'):
                url = ORIGIN + url
            if re.fullmatch(re.escape(ORIGIN) + r'/api/stremio/[A-Za-z0-9_-]+', url):
                return url
    except (RuntimeError, ValueError, TypeError, AttributeError):
        pass
    return None


def choices(endpoint, streams):
    results = []
    for stream in streams:
        if not isinstance(stream, dict):
            continue
        url = stream.get('url') or ''
        if not isinstance(url, str) or not re.fullmatch(re.escape(endpoint) + '/play/[A-Za-z0-9]+', url):
            continue
        codes = (stream.get('behaviorHints') or {}).get('audioLanguages') or []
        codes = [c for c in codes if isinstance(c, str) and c.lower() not in ('', 'und', 'mul', 'zxx')]
        priority = min(map(rank, codes), default=2)
        language = ('Czech', 'English', 'Unconfirmed' if not codes else language_name(codes[0]))[priority]
        quality = ' '.join(str(stream.get('name') or '').split())
        title = ' '.join(str(stream.get('title') or '').splitlines()[:1])
        results.append((priority, '  ·  '.join(filter(None, [language, quality, title])), url))
    return sorted(results, key=lambda source: source[0])


def pick(addon, params, dialog, title):
    """False falls through to the official add-on for setup, casting or recovery."""
    if addon.getSetting('cz_cast') != 'true':
        if not xbmcgui.Dialog().yesno('Czech audio first',
                'Use the Real-Debrid Cast connection from your linked DMM add-on to rank sources? '
                'RD Stream sends the title ID and episode to DMM. Choose No for the standard picker.'):
            return False
        addon.setSetting('cz_cast', 'true')
    endpoint = linked_endpoint()
    if not endpoint:
        return False
    sid = params['id']
    if params['kind'] == 'series':
        sid += ':{season}:{episode}'.format(**params)
    try:
        with open_url(endpoint + '/stream/' + params['kind'] + '/' + sid + '.json', timeout=12) as response:
            options = choices(endpoint, json.loads(response.read(1024 * 1024)).get('streams', []))
    except HTTPError as error:
        if error.code == 429:
            dialog.ok(title, 'Wait five seconds before searching this title again.')
            return True
        return False
    except (OSError, HTTPException, AttributeError, ValueError, TypeError):
        return False
    if not options:
        return False
    message = ('Czech first  ·  English fallback' if options[0][0] == 0 else
               'No Czech tag  ·  English first' if options[0][0] == 1 else 'No Czech or English audio tags')
    selected = dialog.select(title, [option[1] for option in options], message)
    if selected >= 0:
        return dict(cast=options[selected][2], title=title)
    return True

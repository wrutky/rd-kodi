"""Per-title RD Cast choices. Never persist Cast URLs."""
from http.client import HTTPException
import json
import re
import time
from urllib.error import HTTPError

import xbmc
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


def choices(endpoint, streams, audio='Czech'):
    results = []
    for stream in streams:
        if not isinstance(stream, dict):
            continue
        url = stream.get('url') or ''
        if not isinstance(url, str) or not re.fullmatch(re.escape(endpoint) + '/play/[A-Za-z0-9]+', url):
            continue
        hints = stream.get('behaviorHints')
        codes = hints.get('audioLanguages') if isinstance(hints, dict) else []
        if not isinstance(codes, list):
            codes = []
        codes = [c for c in codes if isinstance(c, str) and c.lower() not in ('', 'und', 'mul', 'zxx')]
        priority = min(map(rank, codes), default=2)
        language = ('Czech' if priority == 0 else 'English' if priority == 1 else
                    language_name(codes[0]) if codes else 'Unconfirmed')
        if priority == 0 and any(rank(c) == 1 for c in codes):
            language = 'Czech / English'
        if audio == 'Any':
            priority = 0
        elif audio == 'English':
            priority = 0 if any(rank(c) == 1 for c in codes) else 1
        quality = ' '.join(str(stream.get('name') or '').split())
        title = ' '.join(str(stream.get('title') or '').splitlines()[:2])
        results.append((priority, '  ·  '.join(filter(None, [language, quality, title])), url))
    return sorted(results, key=lambda source: source[0])


def file_size(option):
    match = re.search(r'(\d+(?:\.\d+)?)\s*([MGT])I?B\b', option[1].upper())
    if not match:
        return float('inf')
    return float(match[1]) * {'M': 1/1024, 'G': 1, 'T': 1024}[match[2]]


def resolution(option):
    match = re.search(r'(?<!\d)(2160|1440|1080|720|576|480)[PI]|\b4K\b', option[1].upper())
    return int(match[1] or 2160) if match else 0


def ordered(options, order, maximum, height):
    visible = [o for o in options if (not maximum or file_size(o) <= maximum)
               and (not height or resolution(o) == height)]
    if order == 'Small files':
        return sorted(visible, key=lambda o: (o[0], file_size(o)))
    if order == 'Best resolution':
        return sorted(visible, key=lambda o: (o[0], -resolution(o)))
    return visible


def pick(addon, params, dialog, title, cz=True):
    endpoint = linked_endpoint_if_allowed(addon, cz)
    if not endpoint:
        return False
    sid = params['id']
    if params['kind'] == 'series':
        sid += ':{season}:{episode}'.format(**params)
        title += ' · S{season:02d}E{episode:02d}'.format(**params)
    url = endpoint + '/stream/' + params['kind'] + '/' + sid + '.json'
    defaults = ['DMM order', 'Czech' if cz else 'Any', 0, 0]
    settings = defaults[:]
    streams = []
    refresh = True
    retry_at = 0
    while True:
        if refresh:
            refresh = False
            if time.monotonic() < retry_at:
                dialog.notification('Refresh links', 'Allow five seconds between DMM searches')
            else:
                try:
                    with open_url(url, timeout=12) as response:
                        fresh = json.loads(response.read(1024 * 1024))['streams']
                    if not isinstance(fresh, list):
                        raise ValueError()
                    if streams and streams == fresh:
                        dialog.notification('Refresh links', 'DMM returned the same sources')
                    streams = fresh
                except (OSError, HTTPException, KeyError, ValueError, TypeError) as error:
                    dialog.notification('DMM', 'Wait five seconds before trying again' if
                                        isinstance(error, HTTPError) and error.code == 429 else
                                        'Search failed · Try Refresh links or the standard picker')
                retry_at = time.monotonic() + 5
        order, audio, maximum, height = settings
        options = choices(endpoint, streams, audio)
        visible = ordered(options, order, maximum, height)
        summary = '{} of {} sources  ·  {}  ·  {}'.format(len(visible), len(options), order,
                  'Any audio' if audio == 'Any' else audio + ' first')
        actions = ['Sort and filter', 'Refresh links', 'Find more  ·  Scan QR with phone']
        labels = [o[1] for o in visible]
        rows = (labels + actions if cz else actions + labels) + ['Standard DMM picker']
        index = dialog.select(title, rows, summary)
        if index < 0:
            return True
        if index == len(rows) - 1:
            return False
        source = index if cz else index - len(actions)
        if 0 <= source < len(visible):
            return dict(cast=visible[source][2], title=title)
        action = index - len(labels) if cz else index
        if action == 2:
            # DMM checks the current list before opening its QR screen.
            delay = retry_at - time.monotonic()
            if delay > 0:
                dialog.notification('Find more', 'Opening DMM in a few seconds')
                if xbmc.Monitor().waitForAbort(delay):
                    return True
            return 'phone'
        if action == 1:
            refresh = True
        else:
            settings = filters(dialog, settings, defaults)


def linked_endpoint_if_allowed(addon, cz):
    key = 'cz_cast' if cz else 'adult_cast'
    if addon.getSetting(key) != 'true':
        if not xbmcgui.Dialog().yesno('Czech audio first' if cz else 'DMM source controls',
                'Use the Real-Debrid Cast connection from your linked DMM add-on to sort and refresh sources? '
                'RD Stream sends the title ID and episode to DMM. Choose No for the standard picker.'):
            return None
        addon.setSetting(key, 'true')
    return linked_endpoint()


def filters(dialog, settings, defaults):
    fields = ['Sort', 'Audio priority', 'Maximum size', 'Resolution']
    values = [['DMM order', 'Small files', 'Best resolution'], ['Any', 'Czech', 'English'],
              [0, 1, 2, 5, 10, 20, 50], [0, 2160, 1440, 1080, 720, 480]]
    def label(i, value):
        return str(value) + ['', '', ' GB', 'p'][i] if value else 'Any'
    while True:
        rows = [field + '  ·  ' + label(i, settings[i]) for i, field in enumerate(fields)]
        i = dialog.select('Sort and filter', rows + ['Reset filters', 'Show results'],
                          'Audio priority applies before sorting')
        if i < 0 or i == 5:
            return settings
        if i == 4:
            settings = defaults[:]
            continue
        selected = dialog.select(fields[i], [label(i, v) for v in values[i]])
        if selected >= 0:
            settings[i] = values[i][selected]

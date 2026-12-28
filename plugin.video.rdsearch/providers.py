"""Opt-in clients for configured Comet and MediaFusion stream resources."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.parse import urlsplit

import xbmcaddon
import xbmcgui

NAMES = ('Comet', 'MediaFusion')


def valid(url):
    try:
        parts = urlsplit(url)
        return bool(parts.scheme == 'https' and parts.hostname and not parts.username
                    and not parts.password and not parts.query and not parts.fragment
                    and parts.port != 0 and not re.search(r'[\s|\\@#?]', url)
                    and not set(parts.path.split('/')).intersection({'.', '..'}))
    except ValueError:
        return False


def linked(name, dialog=None):
    try:
        source = xbmcaddon.Addon('plugin.video.' + name.lower())
        host = source.getSetting('base_url').strip().rstrip('/')
        secret = source.getSetting('secret_string').strip().strip('/')
        prefix = (source.getSetting('stremio_api_prefix') or '').strip().strip('/') if name == 'Comet' else ''
        url = '/'.join(filter(None, (host, prefix, secret)))
        if not valid(host) or not valid(url):
            if dialog:
                dialog.ok(name, 'Check the HTTPS base URL in the provider add-on settings.')
            return ''
        if not secret:
            if dialog:
                dialog.ok(name, 'Kodi has no saved configuration. ' + (
                    'Choose Pair directly with phone in RD Stream and select Real-Debrid before Setup Kodi.'
                    if name == 'Comet' else 'Finish pairing the add-on and save its settings.'))
            return ''
        return url
    except (RuntimeError, AttributeError, TypeError):
        if dialog:
            dialog.ok(name, 'Kodi cannot read this add-on. Check it is installed and enabled.' +
                      (' You can also choose Pair directly with phone.' if name == 'Comet' else ''))
        return ''


def configured(addon):
    result = {}
    for name in NAMES:
        value = addon.getSetting('provider_' + name.lower())
        url = linked(name) if value == 'linked' else value
        if url and valid(url):
            result[name] = url
    return result


def configure(addon, dialog):
    while True:
        enabled = configured(addon)
        labels = []
        for name in NAMES:
            state = 'On' if name in enabled else ('Check setup' if addon.getSetting(
                'provider_' + name.lower()) else 'Off')
            labels.append(name + '  ·  ' + state)
        index = dialog.select('Search providers', labels, 'Adults and Czech  ·  DMM stays available')
        if index < 0:
            return
        name = NAMES[index]
        actions = ['Use configured Kodi add-on', 'Enter private manifest URL', 'Turn off']
        if name == 'Comet':
            actions.insert(0, 'Pair directly with phone')
        choice = dialog.select(name, actions)
        if name == 'Comet' and choice == 0:
            from comet_pair import connect
            connect(addon, dialog)
            continue
        if name == 'Comet':
            choice -= 1
        if choice < 0:
            continue
        key = 'provider_' + name.lower()
        if choice == 2:
            addon.setSetting(key, '')
            continue
        if choice == 0:
            url = linked(name, dialog)
            if not url:
                continue
        else:
            url = xbmcgui.Dialog().input(name + ' · HTTPS manifest URL', option=xbmcgui.ALPHANUM_HIDE_INPUT).strip()
            if not url:
                continue
            if not valid(url) or not url.endswith('/manifest.json') or not urlsplit(url).path[:-14]:
                dialog.ok(name, 'Use the full configured HTTPS address ending in /manifest.json.')
                continue
            url = url[:-len('/manifest.json')]
        notice = ('Use the connection from the configured Kodi add-on?' if choice == 0 else
                  'Save this private address in Kodi settings on this device in plain text?')
        if xbmcgui.Dialog().yesno(name, notice + ' Send movie and episode IDs from Adults and Czech to '
                                  + urlsplit(url).netloc + '? Only enable a server you trust.'):
            addon.setSetting(key, 'linked' if choice == 0 else url)


def fetch_all(endpoints, kind, sid, opener):
    def fetch(name):
        url = endpoints[name] + '/stream/' + kind + '/' + sid + '.json'
        if name == 'Comet':
            url += '?kodi=1'
        try:
            with opener(url, timeout=12) as response:
                rows = json.loads(response.read(4 * 1024 * 1024))['streams']
            if isinstance(rows, list):
                return rows
        except (OSError, HTTPException, KeyError, ValueError, TypeError):
            pass
        return None

    if len(endpoints) == 1:
        name = next(iter(endpoints))
        return {name: fetch(name)}
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip(endpoints, pool.map(fetch, endpoints)))


def normalize(name, endpoint, streams):
    """Only direct provider playback routes, never P2P, setup or sync actions."""
    base = urlsplit(endpoint)
    if name == 'Comet':
        prefix = endpoint + '/playback/'
    else:
        root, secret = endpoint.rsplit('/', 1)
        prefix = root + '/streaming_provider/' + secret + '/playback/'
    for row in streams:
        if not isinstance(row, dict):
            continue
        url = row.get('url')
        if not isinstance(url, str) or not url.startswith(prefix) or re.search(r'[\s|\\#]', url):
            continue
        try:
            parsed = urlsplit(url)
            if parsed.netloc != base.netloc or '..' in parsed.path.split('/'):
                continue
        except ValueError:
            continue
        hints = row.get('behaviorHints')
        hints = hints if isinstance(hints, dict) else {}
        meta = hints.get('cometKodiMetaV1')
        meta = meta if isinstance(meta, dict) else {}
        codes = hints.get('audioLanguages') or meta.get('languages') or []
        size = hints.get('videoSize')
        parts = []
        if isinstance(size, (int, float)) and 0 < size < 10**16:
            parts.append(('{:.2f} GB'.format(size / 1024**3) if size >= 1024**3
                          else '{:.1f} MB'.format(size / 1024**2)))
        parts.append(str(row.get('name') or ''))
        details = str(hints.get('filename') or row.get('description') or row.get('title') or '')
        yield dict(name=' · '.join(parts), title=details, url=url, behaviorHints=dict(audioLanguages=codes))

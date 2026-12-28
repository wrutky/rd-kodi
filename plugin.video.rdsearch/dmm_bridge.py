"""Invoke the official Kodi DMM source chooser. Account linking belongs to DMM."""
import json
import re
from http.client import HTTPException
from urllib.parse import urlencode

import xbmc
from episodes import Episodes
from profiles import permitted
from transport import open_url

SETUP = ('Add https://debridmediamanager.com/repo/ in Kodi File manager.[CR][CR]'
         'Install repository.dmm from ZIP. Then open Install from repository > DMM Repository > '
         'Video add-ons and install or enable Debrid Media Manager.[CR][CR]'
         'Return here and select the title again. DMM will offer phone pairing.')


def imdb_id(value, poster=''):
    if isinstance(value, str) and re.fullmatch(r'tt[0-9]{5,12}', value):
        return value
    # Support bundled picks and chart caches created before 1.7.
    match = re.fullmatch(r'https://images\.metahub\.space/poster/\w+/(tt[0-9]{5,12})/img', poster or '')
    return match[1] if match else ''


def installed():
    return xbmc.getCondVisibility('System.AddonIsEnabled(plugin.video.dmm)')


def episode_choice(identifier, dialog, title):
    url = 'https://v3-cinemeta.strem.io/meta/series/' + identifier + '.json'
    try:
        with open_url(url, timeout=9) as response:
            videos = json.loads(response.read(8 * 1024 * 1024))['meta']['videos']
        episodes, seen = Episodes(), set()
        for video in videos:
            if not isinstance(video, dict):
                continue
            try:
                season = int(str(video.get('season')))
                number = int(str(video.get('episode', video.get('number'))))
            except ValueError:
                continue
            if season < 0 or number < 1 or (season, number) in seen:
                continue
            seen.add((season, number))
            episodes.add(season, number, str(video.get('name') or video.get('title') or ''),
                         'DMM', dict(season=season, episode=number))
    except (HTTPException, OSError, ValueError, KeyError, TypeError):
        dialog.ok(title, 'Could not load the episode list from Cinemeta. Try again later.')
        return
    return episodes.choose(dialog, title)


def search(entry, dialog, kids, age=None, addon=None, cz=False):
    if kids and (not entry.get('kids_dmm') or type(age) is not int or not 0 <= age <= 17
                 or not permitted(entry.get('certificate'), age)):
        return
    identifier = imdb_id(entry.get('imdb'))
    kind = entry['kind']
    if not identifier or kind not in ('movie', 'series'):
        return
    has_dmm = installed()
    extra = {}
    if addon is not None and not kids:
        from providers import configured
        extra = configured(addon)
    if not has_dmm and not extra:
        dialog.ok('Set up Debrid Media Manager', SETUP)
        return
    params = dict(action='play', kind=kind, id=identifier, choose=1)
    if kind == 'series':
        selection = episode_choice(identifier, dialog, entry['name'])
        if not selection:
            return
        params.update(selection)
    if addon is not None and not kids:
        from cz_sources import pick
        choice = pick(addon, params, dialog, entry['name'], cz, extra, has_dmm)
        if choice == 'phone':
            params['action'] = 'cast'
        elif choice:
            return choice
    # DMM supports handle -1 for context actions and opens its own player.
    xbmc.executebuiltin('RunPlugin(plugin://plugin.video.dmm/?' + urlencode(params) + ')')

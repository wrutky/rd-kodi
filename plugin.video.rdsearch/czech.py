"""Czech library matches, curated discovery and optional online search."""
from concurrent.futures import ThreadPoolExecutor
import os
import unicodedata
from transport import open_url
from cz_sources import czech, rank
import hashlib
from http.client import HTTPException
import json
from urllib.error import HTTPError
from urllib.parse import quote

import xbmc
import xbmcgui

from artwork import identify
from catalog import GENRES, add_debrid, local_catalog, rpc, enrich, metadata_card, online_metadata
from episodes import SIDE_FILE
from library import api, records


def folded(text):
    return ''.join(ch for ch in unicodedata.normalize('NFKD', text.casefold()) if ch.isalnum())


def picks():
    with open(os.path.join(os.path.dirname(__file__), 'resources', 'czech.json'), encoding='utf-8') as file:
        data = json.load(file)
    groups = []
    with open(os.path.join(os.path.dirname(__file__), 'resources', 'cz_genres.json'), encoding='utf-8') as file:
        genres = json.load(file)
    for label in ('České filmy', 'České seriály', 'České pohádky', 'Rodinné filmy',
                  'Světové seriály', 'Filmové hity'):
        cards = []
        for name, alias, year, imdb, kind in data[label]:
            item = metadata_card(dict(type=kind, name=name, year=year, id=imdb,
                    poster='https://images.metahub.space/poster/small/' + imdb + '/img',
                    background='https://images.metahub.space/background/medium/' + imdb + '/img'))
            item.update(alias=alias, cz_pick=True, genres=genres.get(imdb, []))
            cards.append(item)
        groups.append((label, cards))
    return groups


def online_search(query):
    def lookup(kind):
        url = 'https://v3-cinemeta.strem.io/catalog/{}/top/search={}.json'.format(kind, quote(query, safe=''))
        try:
            with open_url(url, timeout=6) as reply:
                rows = json.loads(reply.read(4 * 1024 * 1024))['metas']
            cards = [metadata_card(row) for row in rows if row.get('type') == kind and row.get('name')]
            return [dict(c, cz_pick=True) for c in cards if c['imdb']]
        except (OSError, HTTPException, AttributeError, KeyError, ValueError, TypeError):
            return []
    with ThreadPoolExecutor(max_workers=2) as pool:
        return [c for result in pool.map(lookup, ('movie', 'series')) for c in result]


def tagged(row):
    return any(czech(track.get('language')) for track in
               (row.get('streamdetails') or {}).get('audio') or [])


def rd_audio(info):
    audio = ((info or {}).get('details') or {}).get('audio')
    if isinstance(audio, dict):
        audio = list(audio.values())
    if not isinstance(audio, list) or not audio:
        return None
    for track in audio:
        if isinstance(track, dict) and czech(track.get('lang_iso') or track.get('lang')):
            return True
    return False


def verified_downloads(token, warnings):
    # Session cache only. Do not store URLs, filenames or account credentials.
    window = xbmcgui.Window(10000)
    progress = xbmcgui.DialogProgress()
    progress.create('Czech audio', 'Loading Real-Debrid download history…')
    missing = 0
    try:
        rows = [r for r in records(token, 'downloads') if r.get('id') and r.get('download')
                and r.get('filename') and not SIDE_FILE.search(r['filename']) and identify(r['filename'])]
        for i, row in enumerate(rows):
            if progress.iscanceled():
                warnings.append('Scan cancelled • Partial results')
                break
            progress.update(100 * i // len(rows), 'Checking audio  ·  {} / {}'.format(i+1, len(rows)))
            fingerprint = json.dumps([row['id'], row['filename'], row.get('filesize'), row.get('generated')])
            prop = 'RD.Czech.' + hashlib.sha256(fingerprint.encode()).hexdigest()
            cached = window.getProperty(prop)
            if not cached:
                try:
                    result = rd_audio(api(token, 'streaming/mediaInfos/' + quote(str(row['id']), safe='')))
                except HTTPError as error:
                    if error.code not in (400, 404, 415, 503):
                        raise
                    result = None
                xbmc.sleep(300)
                if result is None:
                    missing += 1
                    continue
                cached = 'yes' if result else 'no'
                window.setProperty(prop, cached)
            if cached == 'yes':
                yield row
    except (OSError, ValueError, KeyError, HTTPException, TypeError, AttributeError):
        warnings.append('Real-Debrid scan incomplete')
    finally:
        progress.close()
    if missing:
        warnings.append('{} files without audio details'.format(missing))


def shelves(token, online):
    warnings, cards = [], []
    try:
        cards.extend(local_catalog('movie', audio_filter=tagged))
        episodes = rpc('VideoLibrary.GetEpisodes', properties=['tvshowid', 'streamdetails'])
        shows = {e['tvshowid'] for e in episodes.get('episodes', []) if tagged(e)}
        for show in local_catalog('series'):
            if show['sources'][0][1] in shows:
                cards.append(show)
    except (RuntimeError, ValueError, KeyError, TypeError):
        warnings.append('Kodi scan incomplete')
    if token:
        recent = add_debrid(cards, token, warnings, verified_downloads(token, warnings))
        if online:
            for entry in [c for c in recent if not c['poster']][:4]:
                result = online_metadata((entry['kind'], entry['name'], entry['year']))
                if result:
                    enrich(entry, metadata_card(result))
    for entry in cards:
        entry['czech'] = True
    groups = [('Movies with Czech audio', [c for c in cards if c['kind'] == 'movie']),
              ('TV shows with Czech audio', [c for c in cards if c['kind'] == 'series'])]
    curated = picks()
    groups.extend(curated)
    cards = cards + [entry for _, row in curated for entry in row]
    for heading, tags in GENRES:
        groups.append((heading, [c for c in cards if tags.intersection(g.casefold() for g in c['genres'])]))
    return [(h, items) for h, items in groups if items], warnings


def select_audio():
    monitor = xbmc.Monitor()
    for _ in range(40):
        if monitor.waitForAbort(0.25):
            return
        try:
            player = next((p['playerid'] for p in rpc('Player.GetActivePlayers') if p['type'] == 'video'), None)
            if player is None:
                continue
            state = rpc('Player.GetProperties', playerid=player, properties=['audiostreams', 'currentaudiostream'])
            tracks = state.get('audiostreams') or []
            if not tracks:
                continue
            best = min(tracks, key=lambda t: rank(t.get('language')))
            priority = rank(best.get('language'))
            if priority == 2:
                break
            if rank((state.get('currentaudiostream') or {}).get('language')) != priority:
                rpc('Player.SetAudioStream', playerid=player, stream=best['index'])
            if priority == 1:
                xbmcgui.Dialog().notification('Czech', 'Czech audio unavailable · Playing English')
            return
        except (RuntimeError, KeyError, TypeError):
            continue
    xbmcgui.Dialog().notification('Czech', 'Check Audio settings • Czech track not selected')

"""Build the Czech profile from file-level audio track tags only."""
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


def czech(value):
    tag = str(value or '').strip().casefold().replace('_', '-')
    return tag in ('czech', 'čeština', 'česky') or tag.split('-')[0] in ('cs', 'ces', 'cze')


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
            if czech((state.get('currentaudiostream') or {}).get('language')):
                return
            for track in state.get('audiostreams', []):
                if czech(track.get('language')):
                    rpc('Player.SetAudioStream', playerid=player, stream=track['index'])
                    return
        except (RuntimeError, KeyError, TypeError):
            continue
    xbmcgui.Dialog().notification('Czech', 'Check Audio settings • Czech track not selected')

"""Build title shelves from Kodi, completed RD items and public catalog metadata."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from datetime import date
import releases
import json
import os
import re
from transport import open_url as urlopen

import xbmc

from controls import library_audio
from dmm_bridge import imdb_id
from artwork import identify, identify_path, key, image, online_metadata
from library import records, resolution
from episodes import SIDE_FILE
from profiles import permitted, rating, AGES

GENRES = [
    ('Action & adventure', {'action', 'adventure'}),
    ('Comedy', {'comedy'}),
    ('Crime & mystery', {'crime', 'mystery'}),
    ('Science fiction & fantasy', {'sci-fi', 'science fiction', 'fantasy'}),
    ('Drama', {'drama'}),
    ('Thrillers & horror', {'thriller', 'horror'}),
    ('Animation', {'animation'}),
    ('Documentaries', {'documentary'}),
    ('Romance', {'romance'}),
    ('Family night', {'family', 'kids'}),
]


def rpc(method, **params):
    payload = json.dumps(dict(jsonrpc='2.0', id=1, method=method, params=params))
    response = json.loads(xbmc.executeJSONRPC(payload))
    if 'error' in response:
        raise RuntimeError('Kodi could not complete ' + method)
    return response['result']


def card(kind, name, year='', poster='', background='', plot='', genres=None, rating='', imdb=''):
    year = str(year or '')[:4]
    return dict(kind=kind, name=name, year=year if year.isdigit() else '',
                poster=poster, background=background, plot=plot or '', genres=genres or [],
                rating=str(rating or ''), imdb=imdb_id(imdb, poster), sources=[], qualities=set())


def metadata_card(row):
    item = card(row['type'], row['name'], row.get('releaseInfo') or row.get('year'),
                image(row, 'poster'), image(row, 'background'), row.get('description'),
                row.get('genres') or row.get('genre'), row.get('imdbRating'), row.get('imdb_id') or row.get('id'))
    item['tmdb'] = str(row.get('moviedb_id') or '')
    try:
        item['released'] = date.fromisoformat(str(row.get('released'))[:10]).isoformat()
    except ValueError:
        item['released'] = ''
    scores = row.get('popularities')
    score = scores.get('trakt') if isinstance(scores, dict) else None
    item['trend'] = score if isinstance(score, (int, float)) and score > 0 else 0
    return item


def public_catalog(kind):
    url = 'https://v3-cinemeta.strem.io/catalog/{}/top.json'.format(kind)
    try:
        with urlopen(url, timeout=7) as reply:
            rows = json.loads(reply.read(4 * 1024 * 1024))['metas']
        items = []
        for row in rows:
            if row.get('type') != kind or not row.get('name'):
                continue
            items.append(metadata_card(row))
        return items
    except (OSError, HTTPException, KeyError, TypeError, AttributeError, ValueError) as err:
        xbmc.log('RD catalog ' + kind + ' failed: ' + str(err)[:160], xbmc.LOGWARNING)
        return []


def catalog_rows(kind, warnings):
    """Persist only public metadata; never store the user's matches or play links."""
    rows = public_catalog(kind)
    try:
        import xbmcvfs
        folder = xbmcvfs.translatePath('special://profile/addon_data/plugin.video.rdsearch/')
        path = os.path.join(folder, 'chart-' + kind + '.json')
        if rows:
            os.makedirs(folder, exist_ok=True)
            with open(path + '.tmp', 'w', encoding='utf-8') as file:
                json.dump(rows, file, default=list)
            os.replace(path + '.tmp', path)
        else:
            with open(path, encoding='utf-8') as file:
                rows = [dict(card(imdb=row.get('imdb'), **{k: row[k] for k in ('kind', 'name', 'year', 'poster', 'background',
                                                   'plot', 'genres', 'rating')}),
                             released=row.get('released', ''), trend=row.get('trend', 0),
                             tmdb=row.get('tmdb', '')) for row in json.load(file)]
            if rows:
                warnings.append('Using saved charts')
    except (ImportError, OSError, TypeError, KeyError, ValueError):
        pass
    if not rows:
        warnings.append('Using offline picks')
        with open(os.path.join(os.path.dirname(__file__), 'resources', 'picks.json'), encoding='utf-8') as file:
            rows = [metadata_card(row) for row in json.load(file)[kind]]
        return ('Movie picks' if kind == 'movie' else 'TV picks'), rows
    return ('Popular movies' if kind == 'movie' else 'Popular TV shows'), rows


def local_catalog(kind, audio_filter=None):
    method, field, id_field = (('GetMovies', 'movies', 'movieid') if kind == 'movie'
                               else ('GetTVShows', 'tvshows', 'tvshowid'))
    fields = ['title', 'year', 'genre', 'plot', 'art', 'mpaa']
    if kind == 'movie':
        fields.append('streamdetails')
    result = rpc('VideoLibrary.' + method, properties=fields,
                 sort={'method': 'dateadded', 'order': 'descending'})
    for row in result.get(field, []):
        if audio_filter and not audio_filter(row):
            continue
        art = row.get('art') or {}
        title = card(kind, row.get('title') or row['label'], row.get('year'),
                     art.get('poster') or art.get('thumb') or '', art.get('fanart') or '',
                     row.get('plot'), row.get('genre'))
        title['certificate'] = rating(row.get('mpaa'))
        title['audio'] = library_audio(row)
        suffix = ' · ' + title['audio'] if title['audio'] else ''
        title['sources'].append((id_field, row[id_field], 'Kodi library' + suffix))
        yield title


def index_cards(cards):
    index = defaultdict(list)
    for entry in cards:
        index[entry['kind'], key(entry['name'])].append(entry)
    return index


def find(index, kind, name, year):
    possible = index.get((kind, key(name)), [])
    exact = [entry for entry in possible if entry['year'] == year]
    if len(exact) == 1:
        return exact[0]
    if len(possible) == 1 and (not year or not possible[0]['year']):
        return possible[0]
    return None


def add_debrid(cards, token, warnings, downloads=None):
    index = index_cards(cards)
    recent = []
    for source in (('downloads',) if downloads is not None else ('torrents', 'downloads')):
        try:
            for row in (downloads if downloads is not None else records(token, source)):
                filename = row['filename']
                if SIDE_FILE.search(filename):
                    continue
                identity = identify(filename)
                if not identity:
                    continue
                kind, name, year = identity
                entry = find(index, *identity)
                if entry is None:
                    entry = card(*identity)
                    index[kind, key(name)].append(entry)
                    cards.append(entry)
                quality = resolution(filename)
                entry['qualities'].add(quality)
                size = row.get('bytes') or row.get('filesize') or 0
                label = '{} · {} · {}'.format('Torrent' if source == 'torrents' else 'Download',
                                             '%.2f GB' % (size / 1e9) if size else 'Size unknown', filename)
                entry['sources'].append((source, row['id'], label, filename))
                recent.append((row.get('added') or row.get('generated') or '', entry))
        except (OSError, ValueError, KeyError, HTTPException, TypeError):
            warnings.append('Could not load Real-Debrid ' + source)
    seen = set()
    newest = []
    for _, entry in sorted(recent, key=lambda pair: pair[0], reverse=True):
        if id(entry) not in seen:
            newest.append(entry)
            seen.add(id(entry))
    return newest


def enrich(entry, other):
    for field in ('imdb', 'poster', 'background', 'plot', 'genres', 'rating'):
        if not entry[field]:
            entry[field] = other[field]


def kids_library(library, family, token):
    age = family['age']
    allowed = [entry for entry in library if permitted(entry.get('certificate'), age)]
    approved = []
    shows = index_cards(allowed)
    for record in family['files'] if token else []:
        if record['age'] > age:
            continue
        identity = identify_path(record.get("path", record["name"])) or ('movie', record['name'], '')
        entry = find(shows, *identity) if identity[0] == 'series' else None
        if entry is None:
            entry = card(*identity)
            entry['certificate'] = 'Parent rating · ' + str(record['age']) + '+'
            approved.append(entry)
            shows[identity[0], key(identity[1])].append(entry)
        entry['sources'].append(('approved', record['selection'], record['name'], record.get('path', record['name'])))
        entry['qualities'].add(resolution(record['name']))
    return allowed + approved, approved


def anime_picks(age=None):
    path = os.path.join(os.path.dirname(__file__), 'resources', 'anime.json')
    picks = []
    with open(path, encoding='utf-8') as stream:
        for row in json.load(stream):
            cert = row.get('certificate', '')
            if age is not None and not permitted(cert, age):
                continue
            item = metadata_card(row)
            item.update(certificate=cert, kids_dmm=age is not None)
            picks.append(item)
    return picks


def anime_rows(items):
    return [('Anime movies', [c for c in items if c['kind'] == 'movie']),
            ('Anime series', [c for c in items if c['kind'] == 'series'])]


def kids_picks(age):
    """Use a reviewed list, independent of unrestricted charts and history."""
    path = os.path.join(os.path.dirname(__file__), 'resources', 'kids.json')
    with open(path, encoding='utf-8') as stream:
        rows = json.load(stream)
    items = []
    for row in rows:
        cert = rating(row.get('certificate'))
        if not permitted(cert, age):
            continue
        entry = metadata_card(row)
        if entry['imdb']:
            entry.update(certificate=cert, kids_dmm=True)
            items.append(entry)
    anime = anime_picks(age)
    known = {c['imdb'] for c in items}
    items.extend(c for c in anime if c['imdb'] not in known)
    # Put newly age-eligible recommendations first within each collection.
    items.sort(key=lambda c: -AGES[c['certificate']])
    shows = [c for c in items if c['kind'] == 'series']
    movies = [c for c in items if c['kind'] == 'movie']
    featured = [c for pair in zip(shows[:5], movies[:5]) for c in pair]
    groups = [('Picks for you', featured), ('Family movie night', movies),
              ('Cartoons and shows', shows)] + anime_rows(anime)
    for title, genre in [('Big adventures', 'Adventure'), ('Laugh together', 'Comedy'),
                         ('Magical worlds', 'Fantasy')]:
        groups.append((title, [c for c in items if genre in c['genres']]))
    return [(h, row) for h, row in groups if row]


def shelves(token, discover, online, family=None):
    library, warnings = [], []
    for kind in ('movie', 'series'):
        try:
            library.extend(local_catalog(kind))
        except (ValueError, KeyError, RuntimeError, TypeError):
            warnings.append('Kodi ' + kind + ' library unavailable')
    if family:
        picks = kids_picks(family['age'])
        library, recent = kids_library(library, family, token)
        discover = False
    else:
        recent = add_debrid(library, token, warnings) if token else []
    groups = []
    if discover:
        cards = []
        index = index_cards(library)
        today = date.today()
        with ThreadPoolExecutor(max_workers=7) as pool:
            charts = [pool.submit(catalog_rows, kind, warnings) for kind in ('movie', 'series')]
            jobs = releases.schedule(pool, today)
            popular = [future.result() for future in charts]
            feeds = {name: job.result() for name, job in jobs.items()}
        featured = releases.rows([c for _, items in popular for c in items], feeds, today, metadata_card)
        seen = set()
        for heading, results in featured + popular:
            for entry in results:
                match = find(index, entry['kind'], entry['name'], entry['year'])
                if match and (not entry['imdb'] or not match['imdb'] or entry['imdb'] == match['imdb']):
                    entry['audio'] = match.get('audio', '')
                    entry['sources'] = match['sources']
                    entry['qualities'] = match['qualities']
                    enrich(entry, match)
                    enrich(match, entry)
                identity = entry['imdb'] or (entry['kind'], key(entry['name']), entry['year'])
                if identity not in seen:
                    seen.add(identity)
                    cards.append(entry)
            groups.append((heading, results))
        anime = anime_picks()
        for entry in anime:
            match = find(index, entry['kind'], entry['name'], entry['year'])
            if match and (not match.get('imdb') or match['imdb'] == entry['imdb']):
                entry['sources'] = match['sources']
                entry['qualities'] = match['qualities']
                entry['audio'] = match.get('audio', '')
                enrich(match, entry)
        groups.extend(anime_rows(anime))
        groups.append(('Also in my library', [c for c in cards if c['sources']]))
        groups.append(('Rated 8 and above', [c for c in cards if re.fullmatch(r'(?:[89]|10)(?:\.\d+)?', c['rating'])]))
    if not discover or discover == 'home':
        if not discover:
            cards = library
        if online:
            # Limit private title searches to recent items without local art.
            missing = [c for c in recent if not c['poster']][:4 if discover else 16]
            queries = [(c['kind'], c['name'], c['year']) for c in missing]
            with ThreadPoolExecutor(max_workers=4) as pool:
                for entry, result in zip(missing, pool.map(online_metadata, queries)):
                    if result:
                        enrich(entry, metadata_card(result))
        if not family:
            groups.append(('Recently added on Real-Debrid', recent[:40]))
        groups.append(('My movies', [c for c in library if c['kind'] == 'movie']))
        groups.append(('My TV shows', [c for c in library if c['kind'] == 'series']))
        groups.append(('4K & above', [c for c in library if c['qualities'] & {'2160p', '4320p'}]))
    if discover == 'home':
        matched = {id(c['sources']) for c in cards if c['sources']}
        cards.extend(c for c in library if id(c['sources']) not in matched)
    if family:
        groups = picks[:1] + groups + picks[1:]
    else:
        for heading, tags in GENRES:
            groups.append((heading, [c for c in cards if tags.intersection(g.casefold() for g in c['genres'])]))
    return [(heading, items) for heading, items in groups if items], list(dict.fromkeys(warnings))

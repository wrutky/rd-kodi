"""Find artwork without opening streams or passing account data to catalog services."""
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.parse import quote
from transport import open_url as urlopen

import xbmc

from episodes import MARKER, PACK

YEAR = re.compile(r'\b(?:19|20)\d{2}\b')
FORMAT = re.compile(r'\b(?:4320p|2160p|1080[pi]|720p|576p|480p|4k|uhd|hdr10?|blu\s*ray|bdrip|web(?:\s*dl|rip)?|remux|[hx]26[45]|hevc|dvdrip)\b', re.I)
POSTER = re.compile(r'https://(?:images\.metahub\.space|image\.tmdb\.org)/[A-Za-z0-9_./-]+')


def identify(filename):
    name = re.split(r'[/\\]', filename)[-1]
    name = re.sub(r'\.(?:mkv|mp4|avi|m4v|mov|ts|wmv|webm|iso|torrent)$', '', name, flags=re.I)
    name = re.sub(r'[._]+', ' ', name).strip()
    episode = MARKER.search(name) or PACK.search(name)
    year = next((m for m in YEAR.finditer(name) if name[:m.start()].strip(' ([')), None)
    end = min([m.start() for m in (episode, year, FORMAT.search(name)) if m] + [len(name)])
    title = ' '.join(name[:end].strip(' -[(').split())
    if not title or len(title) > 120 or re.search(r'[@?=|]|[a-zA-Z0-9]{28,}', title):
        return None
    return ('series' if episode else 'movie', title, year[0] if year and year.start() == end else '')


def key(title):
    return re.sub(r'[\W_]', '', title.casefold())


def unique(candidates, year):
    matches = {url for date, url in candidates if url and (not year or year == date)}
    return matches.pop() if len(matches) == 1 else None


def local_index(wanted):
    index = defaultdict(list)
    for kind, method, field in [('movie', 'GetMovies', 'movies'), ('series', 'GetTVShows', 'tvshows')]:
        if not any(k == kind for k, _ in wanted):
            continue
        request = dict(jsonrpc='2.0', id=1, method='VideoLibrary.' + method,
                       params={'properties': ['title', 'year', 'art', 'thumbnail']})
        try:
            result = json.loads(xbmc.executeJSONRPC(json.dumps(request))).get('result', {})
            for row in result.get(field, []):
                identity = (kind, key(row.get('title') or ''))
                if identity in wanted:
                    art = row.get('art') or {}
                    url = art.get('poster') or art.get('thumb') or row.get('thumbnail')
                    index[identity].append((str(row.get('year')), url))
        except (ValueError, TypeError, RuntimeError, AttributeError):
            continue
    return index


def online_metadata(identity):
    kind, title, year = identity
    endpoint = 'https://v3-cinemeta.strem.io/catalog/{}/top/search={}.json'.format(kind, quote(title, safe=''))
    try:
        with urlopen(endpoint, timeout=3) as response:
            rows = json.loads(response.read(1024 * 1024)).get('metas', [])
        matches = [row for row in rows if row.get('type') == kind
                   and key(row.get('name', '')) == key(title)
                   and (not year or str(row.get('releaseInfo') or row.get('year'))[:4] == year)]
        if len(matches) == 1:
            return matches[0]
    except (OSError, HTTPException, ValueError, TypeError, AttributeError, KeyError):
        return None


def image(row, field):
    url = row.get(field) or ''
    return url if isinstance(url, str) and POSTER.fullmatch(url) else ''


def online_poster(identity):
    return image(online_metadata(identity) or {}, 'poster') or None


def thumbnails(names, online):
    identities = {name: identify(name) for name in names}
    wanted = {identity for identity in identities.values() if identity}
    local = local_index({(kind, key(title)) for kind, title, _ in wanted})
    posters = {identity: unique(local[identity[0], key(identity[1])], identity[2])
               for identity in wanted}
    missing = [identity for identity, url in posters.items() if not url]
    if online and missing:
        with ThreadPoolExecutor(max_workers=4) as pool:
            posters.update(zip(missing, pool.map(online_poster, missing)))
    return {name: posters.get(identity) for name, identity in identities.items()}


def identify_path(path):
    """Use a parent folder for packs with basenames like 'E02.mkv'."""
    parts = re.split(r'[/\\]', path)
    result = identify(parts[-1])
    if result and result[0] == 'series':
        return result
    for part in reversed(parts[:-1]):
        parent = identify(part)
        if parent and parent[0] == 'series':
            return parent
    if len(parts) > 1 and MARKER.search(re.sub(r'[._]', ' ', path)):
        for part in parts[:-1][::-1]:
            parent = identify(part)
            if parent:
                return ('series', parent[1], parent[2])
    return result

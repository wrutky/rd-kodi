"""Public release charts. Cache only dates and public catalog metadata."""
from datetime import date, timedelta
from html import unescape
from http.client import HTTPException
import json
import os
import re
import time

from transport import open_url


def cached(name, url, parse):
    path = None
    saved = []
    try:
        import xbmcvfs
        folder = xbmcvfs.translatePath('special://profile/addon_data/plugin.video.rdsearch/')
        path = os.path.join(folder, 'releases-' + name + '.json')
        age = time.time() - os.path.getmtime(path)
        if 0 <= age < 7 * 86400:
            with open(path, encoding='utf-8') as file:
                rows = json.load(file)
            if isinstance(rows, list) and all(isinstance(r, dict) for r in rows):
                saved = rows
                if age < 6 * 3600:
                    return saved
    except (ImportError, OSError, TypeError, ValueError):
        pass
    try:
        with open_url(url, timeout=5) as reply:
            rows = parse(reply.read(4 * 1024 * 1024).decode('utf-8', 'replace'))
    except (HTTPException, OSError, ValueError, TypeError, KeyError, AttributeError):
        return saved
    if not rows:
        return saved
    if path:
        try:
            os.makedirs(folder, exist_ok=True)
            with open(path + '.tmp', 'w', encoding='utf-8') as file:
                json.dump(rows, file)
            os.replace(path + '.tmp', path)
        except OSError:
            pass
    return rows


def premieres(kind):
    def parse(text):
        fields = ('name', 'imdb_id', 'id', 'type', 'released', 'year', 'releaseInfo', 'poster',
                  'background', 'genres', 'description', 'imdbRating', 'moviedb_id', 'popularities')
        return [{k: row[k] for k in fields if k in row} for row in json.loads(text)['metas']
                if row.get('type') == kind and row.get('name') and row.get('imdb_id')]
    return cached(kind, 'https://v3-cinemeta.strem.io/catalog/' + kind + '/year.json', parse)


def cinemas():
    def parse(text):
        return [{'id': i} for i in dict.fromkeys(re.findall(r'href=["\']/movie/(\d+)(?=[-"\'/])', text))]
    return cached('cinema', 'https://www.themoviedb.org/movie/now-playing', parse)


MONTHS = 'January February March April May June July August September October November December'.split()


def parse_dvd(text):
    rows = []
    for week in re.split(r"""class=['"]reldate\b""", text)[1:]:
        stamp = re.search(r'([A-Za-z]+) (\d{1,2}), (\d{4})', week[:240])
        if not stamp or stamp[1] not in MONTHS:
            continue
        day = date(int(stamp[3]), MONTHS.index(stamp[1]) + 1, int(stamp[2]))
        for cell in re.split(r"""class=['"]dvdcell['"]""", week)[1:]:
            title = re.search(r"""alt=['"](.*?) DVD Release Date['"]""", cell)
            imdb = re.search(r'imdb\.com/title/(tt\d+)/', cell)
            if not title or not imdb or not re.search(r'>\s*DVD\s*</a>', cell):
                continue
            name = unescape(title[1])
            series = re.search(r'(?i)\b(season|series)\b', name)
            rows.append(dict(name=name, type='series' if series else 'movie', imdb_id=imdb[1],
                             dvd=day.isoformat(), poster='https://images.metahub.space/poster/small/' + imdb[1] + '/img'))
    return rows


def discs(month):
    url = 'https://www.dvdsreleasedates.com/releases/{}/{}/new-dvd-releases-{}-{}'.format(
        month.year, month.month, MONTHS[month.month-1].lower(), month.year)
    return cached('dvd-' + str(month.month), url, parse_dvd)


def schedule(pool, today):
    jobs = {k: pool.submit(premieres, k) for k in ('movie', 'series')}
    jobs['cinema'] = pool.submit(cinemas)
    jobs['dvd'] = pool.submit(discs, today)
    if today.day <= 28:
        jobs['previous'] = pool.submit(discs, today.replace(day=1) - timedelta(days=1))
    return jobs


def rows(charts, feeds, today, make_card):
    titles = {c['imdb']: c for c in charts if c.get('imdb')}
    for kind in ('movie', 'series'):
        for data in feeds[kind]:
            if data.get('type') != kind or not data.get('name'):
                continue
            entry = make_card(data)
            if entry['imdb']:
                titles.setdefault(entry['imdb'], entry)
    groups = []
    for kind, label in [('movie', 'movies'), ('series', 'TV shows')]:
        items = [c for c in titles.values() if c['kind'] == kind and c.get('released', '') <= today.isoformat()]
        trending = sorted((c for c in items if c.get('trend')), key=lambda c: c['trend'], reverse=True)
        groups.append(('Trending ' + label, trending[:20]))
        recent = sorted((c for c in items if c.get('released', '') >= (today-timedelta(days=90)).isoformat()),
                        key=lambda c: c['released'], reverse=True)
        groups.append(('Recent ' + label, recent[:24]))
    movies = {c.get('tmdb'): c for c in titles.values() if c['kind'] == 'movie' and c.get('tmdb')
              and c.get('released', '') <= today.isoformat()}
    groups.append(('New in cinemas', [movies[r['id']] for r in feeds['cinema'] if r.get('id') in movies]))
    dvd = {}
    for data in sorted(feeds['dvd'] + feeds.get('previous', []), key=lambda r: r.get('dvd', ''), reverse=True):
        if data.get('type') not in ('movie', 'series') or not data.get('name'):
            continue
        if (today-timedelta(days=28)).isoformat() <= data.get('dvd', '') <= today.isoformat():
            item = make_card(data)
            if item['imdb']:
                original = titles.get(item['imdb'], item)
                dvd.setdefault(item['imdb'], dict(original, dvd=data['dvd'], name=item['name']))
    groups.append(('New on DVD', list(dvd.values())))
    return [(label, items) for label, items in groups if items]

"""Episode numbering shared by poster browsing and Real-Debrid folders."""
from collections import defaultdict
import re

# Match season packs as well as episodes. Never read a resolution like 1920x1080 as S/E.
MARKER = re.compile(
    r'\b(?:(?:s(?:easons?)?\s*(?P<season>\d{1,2})'
    r'(?:[\s-]*e(?:p(?:isode)?)?\s*(?P<episode>\d{1,4}))?)'
    r'|(?P<xseason>\d{1,2})x(?P<xepisode>\d{1,3}))(?=\b|e\d)', re.I)
PACK = re.compile(r'\b(?:complete (?:series|seasons?)|all seasons|series complete)\b', re.I)
SIDE_FILE = re.compile(r'\.(?:srt|vtt|sub|idx|ass|ssa|nfo|txt|jpg|jpeg|png|pdf|mp3|flac|zip|rar|sfv)$', re.I)


def clean(text):
    return re.sub(r'[._]+', ' ', text)


def numbers(path, hint=''):
    """Prefer the filename over enclosing folders, then a single-season pack hint."""
    parts = re.split(r'[/\\]', clean(path))
    name = parts[-1]
    match = MARKER.search(name)
    if match and (match['episode'] or match['xepisode']):
        season = int(match['season'] or match['xseason'])
        first = int(match['episode'] or match['xepisode'])
        episodes = [first]
        tail = name[match.end():]
        while True:
            # A bare range must be adjacent ("E01-03"), so "E01 - 12 Days"
            # does not accidentally create eleven extra episodes.
            extra = re.match(r'(?:(-)|\s*(-?)\s*(?:s(\d{1,2}))?e)(\d{1,3})(?=\b|e\d)', tail, re.I)
            if not extra or (extra[3] and int(extra[3]) != season):
                break
            end = int(extra[4])
            if not episodes[-1] < end <= episodes[-1] + 50:
                break
            if extra[1] or extra[2]:
                episodes.extend(range(episodes[-1] + 1, end + 1))
            else:
                episodes.append(end)
            tail = tail[extra.end():]
        return season, tuple(episodes)

    season = None
    for part in reversed([clean(hint)] + parts):
        found = MARKER.search(part)
        if found:
            if re.match(r'\s*[-–]\s*s?\d', part[found.end():], re.I) and part != name:
                break
            season = int(found['season'] or found['xseason'])
            break
        if re.search(r'\bspecials\b', part, re.I):
            season = 0
            break
    if season is None:
        return None, ()
    single = re.search(r'\be(?:p(?:isode)?)?\s*(\d{1,4})\b', name, re.I)
    if not single and not match:
        single = re.match(r'^\s*(\d{1,3})\b', name)
    return season, (int(single[1]),) if single else ()


def season_label(season):
    if season is None:
        return 'Other files'
    return 'Specials' if season == 0 else 'Season {}'.format(season)


def natural(text):
    return tuple(int(part) if part.isdigit() else part.casefold() for part in re.split(r'(\d+)', text))


def order(path, hint=''):
    season, episodes = numbers(path, hint)
    return (season is None, season or 0, not episodes, episodes, natural(path))


class Episodes:
    def __init__(self):
        self.seasons = defaultdict(dict)

    def add(self, season, episode, title, source, selection):
        # Keep unnumbered files separate, even when the basename is identical.
        key = (episode, 0) if episode is not None else (None, len(self.seasons[season]))
        item = self.seasons[season].setdefault(key, {'title': '', 'versions': []})
        if title:
            item['title'] = title
        item['versions'].append((source, selection))

    def file(self, path, source, selection, hint=''):
        if SIDE_FILE.search(path):
            return
        season, episodes = numbers(path, hint)
        if not episodes:
            self.add(season, None, path, source, selection)
        for episode in episodes:
            self.add(season, episode, '', source, selection)

    def choose(self, dialog, name):
        seasons = sorted(self.seasons, key=lambda n: (n is None, n))
        if not seasons:
            dialog.ok(name, 'No episodes available.')
            return
        labels = [season_label(s) for s in seasons]
        while True:
            index = dialog.select(name, labels)
            if index < 0:
                return
            season = seasons[index]
            group = self.seasons[season]
            keys = sorted(group, key=lambda k: (k[0] is None, k[0], natural(group[k]['title'] or '')))
            rows = []
            for key in keys:
                episode = key[0]
                title = group[key]['title']
                if episode is not None:
                    code = 'S{:02d}E{:02d}'.format(season, episode)
                    title = code + ('  ' + title if title else '')
                rows.append(title)
            while True:
                pos = dialog.select(name + ' · ' + labels[index], rows)
                if pos < 0:
                    break
                versions = group[keys[pos]]['versions']
                which = dialog.select('Choose version', [v[0] for v in versions]) if len(versions) > 1 else 0
                if which >= 0:
                    return versions[which][1]

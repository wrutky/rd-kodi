"""Remote catalog pagination and profile-scoped recommendations."""
import json
from http.client import HTTPException
from urllib.parse import quote

from catalog import metadata_card
from dmm_bridge import imdb_id
from transport import open_url

GENRES = ('Comedy', 'Action', 'Adventure', 'Animation', 'Family', 'Drama', 'Crime', 'Mystery',
          'Fantasy', 'Sci-Fi', 'Romance', 'Thriller', 'Horror', 'Documentary', 'History',
          'Biography', 'Music', 'Sport', 'War', 'Western')


def tags(card):
    return {g.casefold().replace('science fiction', 'sci-fi') for g in card['genres'] if isinstance(g, str)}


def seed_tags(card, kids):
    known = tags(card)
    identifier = imdb_id(card.get('imdb'))
    if known or kids or not identifier:
        return known
    url = 'https://v3-cinemeta.strem.io/meta/{}/{}.json'.format(card['kind'], identifier)
    try:
        with open_url(url, timeout=6) as reply:
            return tags(metadata_card(json.loads(reply.read(4 * 1024 * 1024))['meta']))
    except (HTTPException, OSError, TypeError, ValueError, KeyError, AttributeError):
        return set()


def identity(card):
    return card.get('imdb') or (card['kind'], card['name'].casefold(), card['year'])


def page(kind, genre, offset):
    path = ('genre=' + quote(genre, safe='') + '&' if genre else '') + 'skip=' + str(offset)
    url = 'https://v3-cinemeta.strem.io/catalog/{}/top/{}.json'.format(kind, path)
    with open_url(url, timeout=9) as reply:
        rows = json.loads(reply.read(4 * 1024 * 1024))['metas']
    if not isinstance(rows, list):
        raise ValueError()
    items = []
    for row in rows:
        if not isinstance(row, dict) or row.get('type') != kind or not row.get('name'):
            continue
        entry = metadata_card(row)
        if entry['imdb'] and (not genre or genre.casefold() in tags(entry)):
            items.append(entry)
    return items, len(rows)


def pool(groups, kind):
    result = {}
    for _, cards in groups:
        for card in cards:
            if card['kind'] == kind:
                result.setdefault(identity(card), card)
    return result


class Browse:
    def __init__(self, groups, kind, genre='', seed=None, kids=False, cz=False):
        self.kind, self.genre, self.cz = kind, genre, cz
        self.local = pool(groups, kind)
        self.shared = seed_tags(seed, kids) if seed else set()
        if seed:
            self.genre = next((g for g in GENRES if g.casefold() in self.shared), '')
        self.heading = ('Similar to ' + seed['name'] if seed else
                        ('Movies' if kind == 'movie' else 'TV shows') + '  /  ' + (genre or 'All genres'))
        self.seen = {identity(seed)} if seed else set()
        self.pending = []
        self.remote = not kids and (not seed or bool(self.genre))
        self.offset = 0
        self.last = None
        self.failed = False
        if seed and not self.shared:
            return
        if kids or seed or cz:
            for card in self.local.values():
                if self.shared:
                    if not tags(card) & self.shared:
                        continue
                elif genre and genre.casefold() not in tags(card):
                    continue
                self.add(card)

    def add(self, card):
        key = identity(card)
        if key in self.seen:
            return
        self.seen.add(key)
        local = self.local.get(key)
        if local and (local['sources'] or local.get('cz_pick')):
            card = local
        if self.cz and not card.get('czech'):
            card = dict(card, cz_pick=True)
        self.pending.append(card)

    def more(self):
        return bool(self.pending or self.remote)

    def take(self):
        self.failed = False
        for _ in range(3):
            if self.pending or not self.remote:
                break
            try:
                cards, count = page(self.kind, self.genre, self.offset)
            except (HTTPException, OSError, TypeError, ValueError, KeyError, AttributeError):
                self.failed = True
                break
            signature = tuple(identity(c) for c in cards)
            self.remote = count >= 50 and (not signature or signature != self.last)
            self.last = signature
            self.offset += count
            for card in cards:
                self.add(card)
        if self.shared:
            self.pending.sort(key=lambda c: -len(tags(c) & self.shared))
        batch, self.pending = self.pending[:24], self.pending[24:]
        return batch

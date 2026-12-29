"""Remote-friendly Kodi dialog for the library and discovery shelves."""
import time
import xbmc
from television import TVDialog
import dmm_bridge
import discover
import search_history
import czech
from artwork import key
import xbmcgui

from controls import library_audio
from catalog import rpc, shelves
from episodes import Episodes, numbers, order, SIDE_FILE


def details(entry):
    values = ['Movie' if entry['kind'] == 'movie' else 'TV series', entry['year']]
    if entry.get('dvd'):
        values.append('DVD ' + entry['dvd'])
    elif entry.get('released'):
        values[1] = entry['released']
    if entry.get('cz_pick'):
        values.append('Czech first · English fallback')
    elif entry.get('czech'):
        values.append('Czech audio')
    elif entry.get('audio'):
        values.append('Kodi audio · ' + entry['audio'])
    values.extend(entry['genres'][:1 if entry.get('audio') else 3])
    if entry.get('certificate'):
        values.append(entry['certificate'])
    if entry['rating']:
        values.append('IMDb ' + entry['rating'])
    if '2160p' in entry['qualities']:
        values.append('4K')
    return '   •   '.join(value for value in values if value)


def poster_item(entry, kids=False):
    item = xbmcgui.ListItem(label=entry['name'])
    item.setArt({'poster': entry['poster'], 'fanart': entry['background']})
    item.setProperty('details', details(entry))
    plot = entry['plot'] or ('Choose this title to see available files.' if entry['sources'] else
                            'No matching copy in your library. Select for details.')
    if len(plot) > 132:
        plot = plot[:129].rsplit(' ', 1)[0].rstrip('.,') + '…'
    item.setProperty('synopsis', plot)
    item.setProperty('availability', 'IN MY LIBRARY' if entry['sources'] else 'DISCOVER   /   CATALOG ONLY')
    item.setProperty('cta', ('Episodes' if entry['kind'] == 'series' else 'Watch') if entry['sources'] else 'More info')
    if entry.get('imdb') and not entry['sources'] and (not kids or entry.get('kids_dmm')):
        item.setProperty('availability', 'KIDS   /   DMM' if kids else 'DISCOVER   /   SOURCES')
        item.setProperty('cta', 'Episodes' if entry['kind'] == 'series' else 'Find sources')
        if not entry['plot']:
            item.setProperty('synopsis', ('Choose a season and episode.' if entry['kind'] == 'series'
                                         else 'Choose a version to watch.') if kids else
                             'Check Debrid Media Manager for available sources.')
    if entry.get('cz_pick'):
        item.setProperty('availability', 'CZECH   /   FIND SOURCES')
        item.setProperty('synopsis', 'Audio depends on the selected file. Czech subtitles alone do not count as Czech audio.')
    return item


class Picker(xbmcgui.WindowXMLDialog):
    selected = None

    def onInit(self):
        self.setProperty('RD.Age', 'Age ' + str(self.age))
        self.setFocusId(501)

    def onClick(self, control_id):
        if control_id in (501, 502, 503):
            self.selected = {501: 'kids', 502: 'adults', 503: 'czech'}[control_id]
            self.close()

    def onAction(self, action):
        if action.getId() in (10, 92, 110):
            self.close()


def pick_profile(addon, family):
    window = Picker('RDProfiles.xml', addon.getAddonInfo('path'), 'Default', '1080i')
    window.age = family['age']
    window.doModal()
    result = window.selected
    del window
    return result


def filtered(groups, kind):
    result = []
    for heading, items in groups:
        rows = [c for c in items if c['kind'] == kind]
        if rows:
            result.append((heading, rows))
    return result


def search_titles(groups, query):
    seen, hits = set(), []
    for _, entries in groups:
        for entry in entries:
            identity = (entry['kind'], key(entry['name']), entry['year'])
            match = key(query) in identity[1]
            if entry.get('cz_pick') or entry.get('czech'):
                match = any(czech.folded(query) in czech.folded(name)
                            for name in (entry['name'], entry.get('alias', '')))
            if identity not in seen and match:
                seen.add(identity)
                hits.append(entry)
    return hits


class Home(xbmcgui.WindowXMLDialog):
    cz = False
    kids = False
    kids_age = None
    status = ''
    menu = None
    chosen = None
    tab = 0
    resume = None
    browser = None

    def onInit(self):
        self.row = 0
        self.positions = {}
        self.chosen = None
        self.all_groups = self.groups
        self.history = []
        if self.resume:
            self.history, state = self.resume
            self.groups, self.row, self.positions, self.tab, self.browser = state
            self.resume = None
        self.tabs = ['Home', 'Movies', 'TV shows', 'Anime', 'Library', 'Search', 'Settings', 'Profiles']
        if self.kids:
            self.tabs = ['Home', 'Movies', 'TV shows', 'Anime', 'Search', 'Profiles']
        if self.cz:
            self.tabs = ['Home', 'Movies', 'TV shows', 'Search', 'Profiles']
        self.tabs.insert(3, 'Genres')
        nav = self.getControl(300)
        nav.reset()
        nav.addItems([xbmcgui.ListItem(label=name) for name in self.tabs])
        nav.selectItem(self.tab)
        self.setProperty('RD.Status', self.status)
        self.getControl(10).setLabel(self.heading)
        self.render()

    def navigate(self):
        dialog = xbmcgui.Dialog()
        index = self.getControl(300).getSelectedPosition()
        if index < 0:
            return
        tab = self.tabs[index]
        groups = self.all_groups
        if tab == 'Genres':
            self.genres()
            return
        if tab in ('Settings', 'Profiles'):
            self.menu = tab
            self.close()
            return
        if tab in ('Movies', 'TV shows'):
            groups = filtered(groups, 'movie' if tab == 'Movies' else 'series')
        if tab == 'Anime':
            groups = [(h, items) for h, items in groups if h in ('Anime movies', 'Anime series')]
            titles = [entry for _, items in groups for entry in items]
            for heading, tags in [('Action & adventure', {'Action', 'Adventure'}),
                                  ('Fantasy', {'Fantasy'}), ('Comedy', {'Comedy'}),
                                  ('Drama & romance', {'Drama', 'Romance'}),
                                  ('Science fiction', {'Sci-Fi', 'Science Fiction'})]:
                row = [c for c in titles if tags.intersection(c['genres'])]
                if row:
                    groups.append((heading, row))
        if tab == 'Library':
            groups = [(h, rows) for h, rows in groups if h.startswith(('My ', 'Recently ', '4K'))]
        if tab == 'Search':
            profile = 'czech' if self.cz else 'kids' if self.kids else 'adults'
            query = search_history.prompt(self.addon, profile, dialog, TVDialog(),
                                          'Search titles in your library and featured rows')
            if not query:
                return
            search_history.remember(self.addon, profile, query)
            hits = search_titles(groups, query)
            if self.cz and not hits and dialog.yesno('Czech', 'No local match. Send this search to Cinemeta for more movies and shows?'):
                hits = czech.online_search(query)
            groups = [('Results for “' + query + '”', hits)] if hits else []
        if not groups:
            dialog.notification('RD Stream', 'No matching titles' if tab != 'Library' else
                                'Library empty. Connect Real-Debrid in Settings or add Kodi titles.')
            return
        self.history = []
        self.browser = None
        self.tab = index
        self.groups = groups
        self.row = 0
        self.positions = {}
        self.render()

    def state(self):
        self.positions[self.row] = max(0, self.getControl(100).getSelectedPosition())
        return self.groups, self.row, self.positions.copy(), self.tab, self.browser

    def genres(self, kind=None):
        dialog = TVDialog()
        if not kind:
            index = dialog.select('Browse genres', ['Movies', 'TV shows'])
            if index < 0:
                return
            kind = ('movie', 'series')[index]
        names = discover.GENRES
        if self.kids:
            available = {g for c in discover.pool(self.all_groups, kind).values() for g in discover.tags(c)}
            names = [g for g in names if g.casefold() in available]
        index = dialog.select('Movies' if kind == 'movie' else 'TV shows', ['All genres'] + list(names))
        if index >= 0:
            self.explore(kind, names[index-1] if index else '')

    def explore(self, kind, genre='', seed=None, exclude=()):
        browser = discover.Browse(self.all_groups, kind, genre, seed, self.kids, self.cz)
        if exclude:
            previous = {discover.identity(c) for c in exclude}
            browser.seen.update(previous)
            browser.pending = [c for c in browser.pending if discover.identity(c) not in previous]
        batch = self.batch(browser)
        if not batch:
            return
        self.history.append(self.state())
        self.history = self.history[-8:]
        self.browser = browser
        self.groups = [(browser.heading, batch)]
        self.row, self.positions = 0, {}
        self.tab = self.tabs.index('Genres')
        self.getControl(300).selectItem(self.tab)
        self.render()

    def batch(self, browser):
        batch = browser.take()
        if not batch:
            message = ('Catalog unavailable. Try again.' if browser.failed else
                       'No more matches. Try another genre.')
            xbmcgui.Dialog().notification('RD Stream', message)
        return batch

    def more(self, row):
        heading, cards = self.groups[row]
        if self.browser:
            batch = self.batch(self.browser)
            if batch:
                self.positions[row] = len(cards)
                cards.extend(batch)
                self.render()
            elif not self.browser.more():
                self.positions[row] = len(cards) - 1
                self.render()
            return
        kinds = {c['kind'] for c in cards}
        kind = next(iter(kinds)) if len(kinds) == 1 else None
        if not self.kids and kind and (heading.startswith('Popular ') or heading in discover.GENRES):
            self.explore(kind, heading if heading in discover.GENRES else '', exclude=cards)
        else:
            self.genres(kind)

    def render(self):
        heading, cards = self.groups[self.row]
        self.getControl(11).setLabel('[B]' + heading + '[/B]')
        self.fill(100, cards, self.positions.get(self.row, 0))
        more = self.row + 1 < len(self.groups)
        self.getControl(112).setVisible(more)
        self.getControl(200).setVisible(more)
        if more:
            heading, cards = self.groups[self.row + 1]
            self.getControl(112).setLabel('[B]' + heading + '[/B]')
            self.fill(200, cards, self.positions.get(self.row + 1, 0))
        self.setFocusId(100)

    def fill(self, control_id, cards, position):
        control = self.getControl(control_id)
        control.reset()
        control.addItems([poster_item(entry, self.kids) for entry in cards])
        if not self.browser or self.browser.more():
            heading = self.groups[self.row + int(control_id == 200)][0]
            direct = self.browser or (not self.kids and (heading.startswith('Popular ') or
                     heading in discover.GENRES) and len({c['kind'] for c in cards}) == 1)
            label = 'Load more' if direct else 'More genres'
            tile = xbmcgui.ListItem(label=label)
            tile.setProperty('availability', 'EXPLORE')
            tile.setProperty('cta', label)
            tile.setProperty('synopsis', 'Continue this list.' if direct else 'Choose a genre to keep browsing.')
            control.addItem(tile)
        control.selectItem(position)

    def move(self, delta):
        target = self.row + delta
        if 0 <= target < len(self.groups):
            self.positions[self.row] = max(0, self.getControl(100).getSelectedPosition())
            self.row = target
            self.render()

    def onAction(self, action):
        button = action.getId()
        navigation = self.getFocusId() == 300
        if button in (10, 92, 110):
            if navigation:
                self.getControl(300).selectItem(self.tab)
                self.setFocusId(100)
            elif self.history:
                self.groups, self.row, self.positions, self.tab, self.browser = self.history.pop()
                self.getControl(300).selectItem(self.tab)
                self.render()
            elif self.tab or self.row:
                self.browser = None
                self.getControl(300).selectItem(0)
                self.tab, self.row, self.positions = 0, 0, {}
                self.groups = self.all_groups
                self.render()
            else:
                self.close()
        elif button in (3, 104) and not navigation:
            if self.row == 0:
                self.setFocusId(300)
            else:
                self.move(-1)
        elif button in (4, 105):
            if navigation:
                self.getControl(300).selectItem(self.tab)
                self.setFocusId(100)
            else:
                self.move(1)
        elif button in (5, 6):
            self.move(-2 if button == 5 else 2)

    def onClick(self, control_id):
        if control_id == 300:
            self.navigate()
            return
        if control_id not in (100, 200):
            return
        index = self.getControl(control_id).getSelectedPosition()
        row = self.row + int(control_id == 200)
        if index < 0 or row >= len(self.groups):
            return
        if index == len(self.groups[row][1]):
            self.more(row)
            return
        entry = self.groups[row][1][index]
        self.positions[row] = index
        lookup = entry.get('imdb') and (not self.kids or entry.get('kids_dmm'))
        if lookup or entry.get('genres'):
            dialog = TVDialog(entry['poster'])
            actions = ['My library'] if entry['sources'] else []
            if lookup:
                actions.append('Find sources' if entry['kind'] == 'movie' else 'Episodes')
            actions.append('Find similar')
            choice = dialog.select(entry['name'], actions, details(entry))
            if choice < 0:
                return
            if actions[choice] == 'Find similar':
                self.explore(entry['kind'], seed=entry)
                return
            if actions[choice] != 'My library':
                selection = dmm_bridge.search(entry, dialog, self.kids, self.kids_age,
                                  addon=self.addon, cz=self.cz)
                if isinstance(selection, dict) and 'cast' in selection:
                    self.chosen = selection
                    self.close()
                return
        if not entry['sources']:
            TVDialog(entry['poster']).select(entry['name'], ['Back to browsing'], details(entry),
                (entry['plot'][:530] or '') + '[CR][CR]Catalog only. No matching copy in Kodi or Real-Debrid.')
            return
        try:
            selection = self.choose(entry)
        except (RuntimeError, ValueError, OSError, KeyError, TypeError):
            xbmcgui.Dialog().ok('Playback', 'Could not load this title. Check its availability.')
            return
        if selection:
            self.chosen = selection
            self.close()

    def series(self, entry, dialog):
        episodes = Episodes()
        skipped = 0
        for choice in entry['sources']:
            source, identifier, label = choice[:3]
            filename = choice[3] if len(choice) > 3 else label
            try:
                if source == 'tvshowid':
                    items = rpc('VideoLibrary.GetEpisodes', tvshowid=identifier,
                                properties=['season', 'episode', 'title', 'streamdetails']).get('episodes', [])
                    for row in items:
                        if self.cz and not czech.tagged(row):
                            continue
                        season, number = row.get('season', -1), row.get('episode', -1)
                        if season < 0:
                            season = None
                        if number < 0 or season is None:
                            number = None
                        audio = library_audio(row)
                        title = row.get('title') or row.get('label') or ''
                        if audio:
                            title = audio + ' · ' + title
                        source_label = 'Kodi library' + (' · ' + audio if audio else '')
                        episodes.add(season, number, title, source_label, dict(episodeid=row['episodeid']))
                elif source == 'approved':
                    episodes.file(filename, label, dict(identifier, approved_name=label))
                elif source == 'downloads':
                    episodes.file(filename, label, dict(source=source, play=identifier))
                elif source == 'torrents':
                    # Single-episode torrents need no API call until selected.
                    if numbers(filename)[1]:
                        episodes.file(filename, label, dict(pack=identifier))
                    else:
                        for f, _ in self.get_files(identifier):
                            episodes.file(f['path'], 'Torrent · ' + f['path'],
                                          dict(play=identifier, file=str(f['id'])), filename)
            except (OSError, ValueError, RuntimeError, KeyError, TypeError):
                skipped += 1
        if skipped:
            dialog.notification(entry['name'], 'Some sources could not be loaded.')
        choice = episodes.choose(dialog, entry['name'])
        if choice and 'pack' in choice:
            return self.torrent_file(choice['pack'], dialog)
        return choice

    def torrent_file(self, identifier, dialog):
        files = [f for f, _ in self.get_files(identifier) if not SIDE_FILE.search(f['path'])]
        files.sort(key=lambda f: order(f['path']))
        if not files:
            dialog.ok('Playback', 'No video files available.')
            return
        index = dialog.select('Choose file', [f['path'] for f in files]) if len(files) > 1 else 0
        if index >= 0:
            return {'play': identifier, 'file': str(files[index]['id'])}

    def choose(self, entry):
        dialog = TVDialog(entry['poster'])
        if entry['kind'] == 'series':
            return self.series(entry, dialog)
        choices = entry['sources']
        index = dialog.select(entry['name'], [c[2] for c in choices]) if len(choices) > 1 else 0
        if index < 0:
            return
        source, identifier, label = choices[index][:3]
        if source == 'approved':
            return dict(identifier, approved_name=label)
        if source == 'movieid':
            return {'movieid': identifier}
        if source == 'downloads':
            return {'source': source, 'play': identifier}
        return self.torrent_file(identifier, dialog)


def watch_playback(window):
    # External pickers can start video while our modal dialog is still open.
    class Playback(xbmc.Player):
        finished = False
        ready = False

        def onPlayBackStarted(self):
            if self.isPlayingVideo():
                self.finished = False
                if not window.video_started:
                    window.video_started = True
                    window.close()

        def onAVStarted(self):
            self.onPlayBackStarted()
            if self.isPlayingVideo() and not self.ready:
                self.ready = True
                if not xbmc.getCondVisibility('Window.IsActive(fullscreenvideo)'):
                    xbmc.executebuiltin('ActivateWindow(fullscreenvideo)')

        def onPlayBackStopped(self):
            self.finished = True

        onPlayBackEnded = onPlayBackStopped
        onPlayBackError = onPlayBackStopped

    return Playback()


def position(player):
    try:
        return player.getTime()
    except RuntimeError:
        return None


def wait_for_video(player, cz):
    monitor = xbmc.Monitor()
    for _ in range(150):
        if player.finished or player.isPlayingVideo():
            break
        if monitor.waitForAbort(0.2):
            return False
    # Kodi can report video during prebuffering, before the clock advances.
    # Monitor only startup. Never interrupt a film for a later pause or seek.
    initial = position(player)
    since = time.monotonic()
    checking = True
    while not player.finished and player.isPlayingVideo():
        if cz and player.ready:
            czech.select_audio()
            cz = False
        if checking:
            current = position(player)
            if initial is None:
                initial = current
            if xbmc.getCondVisibility('Player.Paused') and not xbmc.getCondVisibility('Player.Caching'):
                since = time.monotonic()
                initial = current
            elif current is not None and current >= initial + 3:
                checking = False
            elif time.monotonic() - since >= 35:
                checking = False
                stop = xbmcgui.Dialog().yesno(
                    'Video slow to start', 'Stop and try another source? Look for 720p or 1080p H.264.',
                    nolabel='Keep waiting', yeslabel='Stop video', autoclose=15000)
                if stop and not player.finished and player.isPlayingVideo():
                    player.stop()
        if monitor.waitForAbort(0.25):
            return False
    return not monitor.waitForAbort(0.4)


def open_home(addon, token, discover, online, get_files, resolve, family=None, cz=False, before_play=None):
    groups, warnings = czech.shelves(token, online) if cz else shelves(token, discover, online, family)
    dialog = xbmcgui.Dialog()
    if not groups and family:
        TVDialog().ok('Kids', 'No titles available for this age. An adult can approve individual files in the File browser under Settings.')
        return 'Profiles'
    if not groups:
        dialog.ok('RD Library Search', '[CR]'.join(warnings) or
                  'Sign in to Real-Debrid or add movies and shows to Kodi. You can also open Discover.')
        return
    resume = None
    while True:
        window = Home('RDHome.xml', addon.getAddonInfo('path'), 'Default', '1080i')
        window.addon = addon
        window.groups = groups
        window.heading = ('Kids   /   Age ' + str(family['age']) if family else
                          'My account' if token else 'Guest')
        window.cz = cz
        if cz:
            window.heading = 'Czech'
        window.kids = bool(family)
        window.kids_age = family['age'] if family else None
        window.status = '   ·   '.join(warnings) if warnings else ''
        window.get_files = get_files
        window.video_started = False
        watcher = watch_playback(window)
        window.resume = resume
        window.doModal()
        chosen = window.chosen
        if not chosen and not window.video_started:
            return window.menu
        resume = (window.history, (window.groups, window.row, window.positions, window.tab, window.browser))
        if before_play:
            before_play()
        if chosen:
            # The selection already closed the dialog. Do not close it again over video.
            window.video_started = True
            if 'cast' in chosen:
                url = chosen['cast']
                xbmc.Player().play(url, xbmcgui.ListItem(label=chosen['title'], path=url))
            elif 'play' in chosen:
                xbmc.Player().play(resolve(chosen))
            else:
                rpc('Player.Open', item=chosen)
        if not wait_for_video(watcher, cz):
            return
        del watcher, window

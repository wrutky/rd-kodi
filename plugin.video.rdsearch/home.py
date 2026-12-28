"""Remote-friendly Kodi dialog for the library and discovery shelves."""
import xbmc
import xbmcgui

from catalog import rpc, shelves
from episodes import Episodes, numbers, order, SIDE_FILE


def details(entry):
    values = ['Movie' if entry['kind'] == 'movie' else 'TV series', entry['year']]
    values.extend(entry['genres'][:3])
    if entry.get('certificate'):
        values.append(entry['certificate'])
    if entry['rating']:
        values.append('IMDb ' + entry['rating'])
    if '2160p' in entry['qualities']:
        values.append('4K')
    return '   •   '.join(value for value in values if value)


def poster_item(entry):
    item = xbmcgui.ListItem(label=entry['name'])
    item.setArt({'poster': entry['poster'], 'fanart': entry['background'] or entry['poster']})
    item.setProperty('details', details(entry))
    item.setProperty('synopsis', entry['plot'][:225])
    item.setProperty('availability', 'IN MY LIBRARY' if entry['sources'] else 'CATALOG ONLY')
    return item


class Home(xbmcgui.WindowXMLDialog):
    def onInit(self):
        self.row = 0
        self.positions = {}
        self.chosen = None
        self.getControl(10).setLabel('RD    /    ' + self.heading)
        self.render()

    def render(self):
        heading, cards = self.groups[self.row]
        self.getControl(11).setLabel('{}   ·   {} / {}'.format(heading, self.row + 1, len(self.groups)))
        self.fill(100, cards, self.positions.get(self.row, 0))
        more = self.row + 1 < len(self.groups)
        self.getControl(112).setVisible(more)
        self.getControl(200).setVisible(more)
        if more:
            heading, cards = self.groups[self.row + 1]
            self.getControl(112).setLabel(heading)
            self.fill(200, cards, self.positions.get(self.row + 1, 0))
        self.setFocusId(100)

    def fill(self, control_id, cards, position):
        control = self.getControl(control_id)
        control.reset()
        control.addItems([poster_item(entry) for entry in cards])
        control.selectItem(position)

    def move(self, delta):
        target = self.row + delta
        if 0 <= target < len(self.groups):
            self.positions[self.row] = max(0, self.getControl(100).getSelectedPosition())
            self.row = target
            self.render()

    def onAction(self, action):
        button = action.getId()
        if button in (10, 92, 110):  # previous menu, back, right-click
            self.close()
        elif button in (3, 104):  # up, mouse wheel up
            self.move(-1)
        elif button in (4, 105):
            self.move(1)
        elif button in (5, 6):
            self.move(-2 if button == 5 else 2)

    def onClick(self, control_id):
        if control_id not in (100, 200):
            return
        index = self.getControl(control_id).getSelectedPosition()
        row = self.row + int(control_id == 200)
        if index < 0 or row >= len(self.groups):
            return
        entry = self.groups[row][1][index]
        if not entry['sources']:
            xbmcgui.Dialog().ok(entry['name'], (entry['plot'] or details(entry)) +
                                '[CR][CR]No matching title found in Kodi or Real-Debrid.')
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
                                properties=['season', 'episode', 'title']).get('episodes', [])
                    for row in items:
                        season, number = row.get('season', -1), row.get('episode', -1)
                        if season < 0:
                            season = None
                        if number < 0 or season is None:
                            number = None
                        episodes.add(season, number, row.get('title') or row.get('label'),
                                     'Kodi library', dict(episodeid=row['episodeid']))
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
        dialog = xbmcgui.Dialog()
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


def open_home(addon, token, discover, online, get_files, resolve, family=None):
    groups, warnings = shelves(token, discover, online, family)
    dialog = xbmcgui.Dialog()
    if not groups and family:
        dialog.ok('Kids', 'No titles available for this age. An adult can approve individual files from search results.')
        return
    if not groups:
        dialog.ok('RD Library Search', '[CR]'.join(warnings) or
                  'Sign in to Real-Debrid or add movies and shows to Kodi. You can also open Discover.')
        return
    if warnings:
        dialog.notification('RD Library Search', ' · '.join(warnings))
    window = Home('RDHome.xml', addon.getAddonInfo('path'), 'Default', '1080i')
    window.groups = groups
    window.heading = ('KIDS   •   AGE ' + str(family['age']) if family else
                      'DISCOVER' if discover else 'MY LIBRARY')
    window.get_files = get_files
    window.doModal()
    chosen = window.chosen
    del window
    if chosen:
        if 'play' in chosen:
            xbmc.Player().play(resolve(chosen))
        else:
            rpc('Player.Open', item=chosen)

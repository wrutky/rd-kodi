import sys
from itertools import islice
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, quote

import rd_auth
import profiles
import search_history
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from library import LEVELS, api, records, matches, resolution
from artwork import identify, key, thumbnails
from episodes import numbers, order, season_label, SIDE_FILE

addon = xbmcaddon.Addon()
dialog = xbmcgui.Dialog()
handle = int(sys.argv[1])
args = dict(parse_qsl(sys.argv[2][1:], keep_blank_values=True))
title = addon.getAddonInfo('name')
online = addon.getSetting('online_posters') == 'true'
profiles_enabled = False


def item(label, poster=None, **params):
    entry = xbmcgui.ListItem(label=label)
    folder = 'play' not in params
    if poster:
        entry.setArt({'thumb': poster, 'poster': poster, 'icon': poster})
    else:
        entry.setArt({'icon': 'DefaultFolder.png' if folder else 'DefaultVideo.png'})
    actions = [('Playback controls', 'RunPlugin(' + sys.argv[0] + '?controls=1)')]
    if not folder:
        entry.setProperty('IsPlayable', 'true')
        if profiles_enabled:
            action = sys.argv[0] + '?' + urlencode(dict(params, approve='1'))
            actions.append(('Set Kids age for this file', 'RunPlugin(' + action + ')'))
    entry.addContextMenuItems(actions)
    xbmcplugin.addDirectoryItem(handle, sys.argv[0] + '?' + urlencode(params), entry, folder)


def label(name, size):
    amount = '%.2f GB' % (size / 1e9) if size else 'Size unknown'
    return '{} | {} | {}'.format(resolution(name), amount, name)


def listing(rows, **next_params):
    xbmcplugin.setContent(handle, 'videos')
    offset = max(0, int(args.get('offset', 0)))
    # Bound the number of online lookups even for a blank search.
    page_size = 24
    page = list(islice(rows, offset, offset + page_size + 1 if online else None))
    more = online and len(page) > page_size
    if more:
        page.pop()
    if not page:
        dialog.ok(title, 'No matches. Try a broader search or Any resolution.')
        return False
    images = thumbnails([name for name, _, _ in page], online)
    for name, size, params in page:
        item(label(name, size), poster=images[name], **params)
    if more:
        item('Next page', offset=offset + page_size, **next_params)
    return True


def filters():
    if 'offset' in args:
        return args['query'], args['level'], float(args['low']), float(args['high'])
    query = search_history.prompt(addon, 'adults', dialog, dialog, 'Title or keywords (blank for all)')
    if query is None:
        return False
    index = dialog.select('Resolution from filename', LEVELS)
    if index < 0:
        return False
    bounds = []
    for side in ['Minimum', 'Maximum']:
        raw = dialog.input(side + ' GB (0 for no limit)', defaultt='0')
        if not raw:
            return False
        try:
            value = float(raw.replace(',', '.'))
            if not 0 <= value < float('inf'):
                raise ValueError
        except ValueError:
            dialog.ok(title, 'Enter a non-negative size in GB.')
            return False
        bounds.append(value)
    if bounds[1] and bounds[1] < bounds[0]:
        dialog.ok(title, 'Maximum size must be at least the minimum.')
        return False
    search_history.remember(addon, 'adults', query)
    return (query, LEVELS[index], *bounds)


def results(token, source, criteria):
    # Collect before paging so a later API page can still supply an earlier episode.
    groups = {}
    for row in matching_rows(token, source, criteria):
        identity = identify(row[0])
        if identity and identity[0] == 'series':
            group = (key(identity[1]), identity[2])
        else:
            group = len(groups)
        groups.setdefault(group, []).append(row)
    for group in groups.values():
        yield from sorted(group, key=lambda row: order(row[0]))


def matching_rows(token, source, criteria):
    for row in records(token, source):
        name = row['filename']
        size = row.get('bytes') or row.get('filesize') or 0
        if matches(name, size, *criteria):
            if source == 'downloads':
                yield name, size, dict(play=row['id'], source=source)
            else:
                yield name, size, dict(torrent=row['id'])


def files(token, identifier):
    info = api(token, 'torrents/info/' + quote(identifier, safe=''))
    selected = [f for f in info['files'] if f['selected']]
    links = info['links']
    if not links or len(selected) != len(links):
        raise RuntimeError('No individual file links available for this torrent.')
    return [(dict(f, pack=info.get('filename', '')), link) for f, link in zip(selected, links)]


def torrent_listing(token, identifier):
    groups = {}
    for f, _ in files(token, identifier):
        if SIDE_FILE.search(f['path']):
            continue
        season, _ = numbers(f['path'], f['pack'])
        groups.setdefault(season, []).append(f)
    if any(s is not None for s in groups) and 'season' not in args:
        xbmcplugin.setContent(handle, 'seasons')
        for s in sorted(groups, key=lambda n: (n is None, n)):
            item(season_label(s), torrent=identifier, season=str(s) if s is not None else 'other')
        return True
    selection = args.get('season', 'other')
    season = None if selection == 'other' else int(selection)
    ordered = sorted(groups.get(season, []), key=lambda f: order(f['path'], f['pack']))
    rows = ((f['path'].split('/')[-1], f['bytes'], dict(play=identifier, file=f['id']))
            for f in ordered)
    return listing(rows, torrent=identifier, season=selection)


def resolve(token, selection):
    if selection.get('source') == 'downloads':
        row = next((r for r in records(token, 'downloads') if r['id'] == selection['play']), None)
        if not row or ('approved_name' in selection and selection['approved_name'] != row['filename']):
            raise RuntimeError('Download no longer available.')
        url = row.get('download')
    else:
        link = next((link for f, link in files(token, selection['play'])
                     if str(f['id']) == selection['file'] and
                     ('approved_name' not in selection or selection['approved_name'] == f['path'].split('/')[-1])), None)
        if not link:
            raise RuntimeError('File no longer available.')
        url = api(token, 'unrestrict/link', {'link': link}).get('download')
    if not url or not url.startswith(('https://', 'http://')):
        raise RuntimeError('Playback link unavailable.')
    return url


def play(token):
    url = resolve(token, args)
    xbmcplugin.setResolvedUrl(handle, True, xbmcgui.ListItem(path=url))


def tv_settings(token, family):
    """Keep account and file tools accessible from the TV navigation bar."""
    posters = addon.getSetting('online_posters') == 'true'
    choices = ['Account and Premium status' if token else 'Sign in to Real-Debrid',
               'File browser · resolution, size and Kids approvals',
               'Manage profiles' if family else 'Set up Adults and Kids profiles',
               'Online posters · ' + ('On' if posters else 'Off'),
               'Audio and subtitles', 'Manual token settings', 'Refresh catalog', 'Search providers']
    if token:
        choices.append('Sign out on this device')
    from television import TVDialog
    index = TVDialog().select('Settings', choices, 'REAL-DEBRID CONNECTED' if token else 'GUEST')
    if index == 0:
        access = token or rd_auth.authorize(addon)
        if access:
            account = api(access, 'user')
            dialog.ok('Real-Debrid', account['username'] + '   ·   ' + account['type'].capitalize() +
                      ('[CR]Expires ' + account['expiration'][:10] if account.get('expiration') else ''))
    elif index == 1:
        return 'files'
    elif index == 2:
        profiles.configure(addon, dialog, family)
        return 'switch'
    elif index == 3:
        if posters or dialog.yesno('Online posters', 'Send inferred titles to Cinemeta for missing artwork? '
                                  'Titles may contain private text. Kodi loads images from MetaHub or TMDB.'):
            addon.setSetting('online_posters', 'false' if posters else 'true')
    elif index == 4:
        from controls import controls
        controls()
    elif index == 5:
        addon.openSettings()
    elif index == 7:
        import providers
        providers.configure(addon, TVDialog())
    elif index == 8 and dialog.yesno(title, 'Remove saved Real-Debrid credentials from this Kodi profile?'):
        addon.setSetting('oauth', '')
        addon.setSetting('token', '')
    return 'home'


def release_directory():
    # Finish the plugin request before video starts so Kodi cannot reload it on Stop.
    global handle
    if handle >= 0:
        xbmcplugin.endOfDirectory(handle, succeeded=False, cacheToDisc=False)
        handle = -1


def television():
    from home import open_home, pick_profile
    while True:
        family = profiles.profile(addon)
        selection = None
        kids = False
        if family:
            selection = pick_profile(addon, family)
            if not selection:
                return False
            kids = selection == 'kids'
        while True:
            try:
                token = rd_auth.token(addon)
            except (RuntimeError, ValueError, KeyError, OSError):
                token = None
                dialog.notification(title, 'Real-Debrid unavailable. Try signing in again.')
            result = open_home(addon, token, 'home', addon.getSetting('online_posters') == 'true',
                               lambda identifier: files(token, identifier),
                               lambda selection: resolve(token, selection), family if kids else None, cz=selection == "czech", before_play=release_directory)
            if result == 'Profiles':
                if not family:
                    profiles.configure(addon, dialog, None)
                break
            if result != 'Settings' or kids:
                return False
            next_view = tv_settings(token, family)
            if next_view == 'files':
                if handle < 0:
                    xbmc.executebuiltin('ActivateWindow(Videos,plugin://plugin.video.rdsearch/?adults=1,return)')
                    return False
                return True
            if next_view == 'switch':
                break


def browse():
    global profiles_enabled
    if 'controls' in args:
        from controls import controls
        controls()
        return False
    if not args and not television():
        return False
    family = profiles.profile(addon)
    profiles_enabled = bool(family)
    kids = args.get('home') == 'kids'
    if kids and (not family or args != {'home': 'kids'}):
        return False
    if not args or 'adults' in args:
        if family:
            item('Switch profiles', lock='1')
        item('My Library · Poster rows', home='library')
        item('Discover · Cinemeta movies and TV', home='discover')
        item('Manage profiles' if family else 'Set up Adults and Kids profiles', family='1')
        item('Sign in to Real-Debrid', account='login')
        item('Account and Premium status', account='status')
        item('Playback controls · Audio and subtitles', controls='1')
        item('Search completed torrents (total size)', source='torrents')
        item('Search download history (file size)', source='downloads')
        item('Online posters · ' + ('On' if online else 'Off'), posters='1')
        item('Sign out on this device', account='logout')
        item('Manual API token settings', settings='1')
        return True
    if 'family' in args or 'lock' in args:
        if 'family' in args:
            profiles.configure(addon, dialog, family)
        xbmc.executebuiltin('Container.Update(' + sys.argv[0] + ',replace)')
        return False
    if 'posters' in args:
        message = ('Turn off online lookups and use Kodi library artwork only?' if online else
                   'For missing artwork, send titles inferred from filenames to Cinemeta? '
                   'Kodi will load posters from MetaHub or TMDB. Titles may include private text.')
        if dialog.yesno('Online posters', message):
            addon.setSetting('online_posters', 'false' if online else 'true')
            xbmc.executebuiltin('Container.Refresh')
        return False
    if 'settings' in args:
        addon.openSettings()
        return False
    if kids or args.get('home') in ('library', 'discover'):
        from home import open_home
        try:
            token = rd_auth.token(addon)
        except (RuntimeError, ValueError, KeyError, OSError):
            token = None
            dialog.notification(title, 'Real-Debrid unavailable. Try signing in again.')
        open_home(addon, token, args['home'] == 'discover', online,
                  lambda identifier: files(token, identifier),
                  lambda selection: resolve(token, selection), family if kids else None, before_play=release_directory)
        return False
    action = args.get('account')
    if action == 'logout':
        if dialog.yesno(title, 'Remove saved Real-Debrid credentials from this Kodi profile?'):
            addon.setSetting('oauth', '')
            addon.setSetting('token', '')
        return False
    token = rd_auth.authorize(addon) if action == 'login' else rd_auth.token(addon)
    if not token:
        if action != 'login':
            dialog.ok(title, 'Choose Sign in to Real-Debrid first.')
        return False
    if action in ('login', 'status'):
        user = api(token, 'user')
        details = '{}[CR]Account type · {}'.format(user['username'], user['type'].capitalize())
        if user.get('expiration') and user['type'] == 'premium':
            details += '[CR]Premium expires ' + user['expiration'][:10]
        dialog.ok(title, details)
        return False
    if 'approve' in args and family:
        profiles.approve(addon, dialog, family, token, args, lambda identifier: files(token, identifier))
        return False
    if 'play' in args:
        play(token)
    elif 'torrent' in args:
        return torrent_listing(token, args['torrent'])
    elif args.get('source') in ('torrents', 'downloads'):
        criteria = filters()
        if not criteria:
            return False
        query, level, low, high = criteria
        return listing(results(token, args['source'], criteria), source=args['source'],
                       query=query, level=level, low=low, high=high)
    return True


success = False
try:
    success = browse()
except HTTPError as error:
    dialog.ok(title, 'Real-Debrid HTTP {}. Check your token and account or retry later.'.format(error.code))
except RuntimeError as error:
    dialog.ok(title, str(error))
except (OSError, ValueError, KeyError, TypeError, AttributeError):
    dialog.ok(title, 'Connection failed or unexpected Real-Debrid response.')
finally:
    if handle < 0:
        pass
    elif 'play' not in args:
        xbmcplugin.endOfDirectory(handle, succeeded=success, cacheToDisc=False)
    elif not success:
        xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem())

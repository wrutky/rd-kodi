"""Trust-based profile switching and an age-filtered Kids listing."""
import json
import re
from urllib.parse import urlencode
from transport import open_url as urlopen

import xbmcgui

from artwork import identify
from library import records

# Conservative household policy for guidance categories without a numeric age.
AGES = {'G': 0, 'TV-G': 0, 'TV-Y': 0, 'TV-Y7': 7, 'TV-Y7-FV': 7,
        'PG': 10, 'TV-PG': 10, 'PG-13': 13, 'TV-14': 14}


def rating(value):
    text = re.sub(r'^(?:RATED |US:|USA:|MPAA: ?)', '', (value or '').upper().strip()).strip()
    return text if text in AGES else ''


def permitted(value, age):
    return AGES.get(rating(value), 99) <= age


def profile(addon):
    raw = addon.getSetting('family')
    # An empty setting is the first run. JSON null records an explicit opt-out.
    family = json.loads(raw) if raw else {'age': 12, 'files': []}
    if family and ('hash' in family or 'salt' in family):
        family.pop('hash', None)
        family.pop('salt', None)
        save(addon, family)
    return family


def save(addon, family):
    addon.setSetting('family', json.dumps(family))


def hidden_input(dialog, label):
    return dialog.input(label, type=xbmcgui.INPUT_ALPHANUM, option=xbmcgui.ALPHANUM_HIDE_INPUT)


def choose_age(dialog, title, current=0):
    return dialog.select(title, ['All ages'] + ['Age ' + str(age) for age in range(1, 18)], preselect=current)


def configure(addon, dialog, family):
    if family:
        action = dialog.select('Manage profiles', ['Change Kids age',
                              'Remove approved files', 'OMDb rating key', 'Disable profiles'])
        if action < 0:
            return
        if action == 1:
            files = family['files']
            index = dialog.select('Remove from Kids', [f['name'] for f in files]) if files else -1
            if index >= 0:
                files.pop(index)
                save(addon, family)
            return
        if action == 2:
            key = hidden_input(dialog, 'OMDb API key from omdbapi.com (blank to remove)')
            if key or dialog.yesno('OMDb', 'Remove the saved key?'):
                addon.setSetting('omdb', key.strip())
            return
        if action == 3:
            if dialog.yesno('Disable profiles?', 'Remove the age limit and Kids file approvals?'):
                save(addon, None)
                addon.setSetting('omdb', '')
            return
    else:
        action = None
        family = {'files': []}
    age = choose_age(dialog, 'Kids age · PG starts at 10, PG-13 at 13, TV-14 at 14', family.get('age', 12))
    if age < 0:
        return
    family['age'] = age
    save(addon, family)
    dialog.ok('Profiles', 'Kids recommendations follow the selected age. Anyone can switch to Adults and change settings.')


def public_rating(api_key, name):
    identity = identify(name)
    if not identity:
        return None
    kind, title, year = identity
    query = dict(apikey=api_key, t=title, type=kind)
    if year:
        query['y'] = year
    with urlopen('https://www.omdbapi.com/?' + urlencode(query), timeout=6) as reply:
        row = json.loads(reply.read(128 * 1024))
    certificate = rating(row.get('Rated'))
    if row.get('Response') == 'True' and certificate and row.get('Type') == kind:
        return '{} ({})'.format(row['Title'], row['Year']), certificate


def approve(addon, dialog, family, token, params, get_files):
    identifier = params['play']
    path = None
    if params.get('source') == 'downloads':
        name = next((r['filename'] for r in records(token, 'downloads') if r['id'] == identifier), None)
        selection = dict(source='downloads', play=identifier)
    else:
        path = next(('/'.join((f.get('pack') or '', f['path'].lstrip('/')))
                     for f, _ in get_files(identifier)
                     if str(f['id']) == params['file']), None)
        name = path.split('/')[-1] if path else None
        selection = dict(play=identifier, file=params['file'])
    if not name:
        raise RuntimeError('File no longer available.')
    key = addon.getSetting('omdb')
    if key and dialog.yesno('Age rating', 'Look up the inferred title and year on OMDb for ' + name + '?'):
        try:
            result = public_rating(key, name)
        except (OSError, KeyError, ValueError):
            result = None
        if not result:
            dialog.ok('Kids', 'No supported rating found. File was not added.')
            return
        title, cert = result
        age = AGES[cert]
        prompt = 'Confirm this is {} rated {}. Minimum age {}'.format(title, cert, age)
    else:
        age = choose_age(dialog, 'Parent rating · minimum viewing age for ' + name)
        if age < 0:
            return
        prompt = 'Approve this file for ages {} and up?'.format(age)
    if dialog.yesno('Kids', prompt + '[CR]' + name):
        family['files'] = [f for f in family['files'] if f['selection'] != selection]
        family['files'].append(dict(name=name, path=path or name, age=age, selection=selection))
        save(addon, family)
        dialog.notification('Kids', 'Saved file rating')

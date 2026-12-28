import json
import re
from urllib.parse import urlencode
from urllib.request import Request
from transport import open_url as urlopen
from urllib.error import HTTPError

LEVELS = ['Any', '2160p', '1080p', '720p', '480p', '576p', '4320p', 'Unknown']


def resolution(name):
    match = re.search(r'(?<!\d)(4320|2160|1080|720|576|480)(?:[pi]|(?!\d))', name.lower())
    if match:
        return match[1] + 'p'
    if re.search(r'(?<![a-z0-9])(4k|uhd)(?![a-z0-9])', name.lower()):
        return '2160p'
    return 'Unknown'


def matches(name, size, query, level, low, high):
    title = re.sub(r'[._-]', ' ', name.casefold())
    return (all(word in title for word in re.sub(r'[._-]', ' ', query.casefold()).split())
            and (level == 'Any' or resolution(name) == level)
            and (not low and not high or size > 0 and size >= low * 10**9
                 and (not high or size <= high * 10**9)))


def api(token, path, form=None):
    data = urlencode(form).encode() if form else None
    req = Request('https://api.real-debrid.com/rest/1.0/' + path, data,
                  {'Authorization': 'Bearer ' + token})
    try:
        with urlopen(req, timeout=20) as response:
            return json.loads(response.read() or b'[]')
    except HTTPError as error:
        if error.code == 204:
            return []
        raise


def records(token, source):
    offset = 0
    while True:
        batch = api(token, source + '?limit=100&offset=' + str(offset))
        if not batch:
            break
        for row in batch:
            if source == 'downloads' or row.get('status') == 'downloaded':
                yield row
        offset += len(batch)
        if len(batch) < 100:
            break

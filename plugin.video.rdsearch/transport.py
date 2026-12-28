"""Use Kodi's CA store on platforms without a system OpenSSL bundle."""
import ssl
from urllib.request import Request, urlopen

_HEADERS = {'User-Agent': 'RDLibrarySearch/1.6 (Kodi; +https://github.com/wrutky/rd-kodi)',
            'Accept': 'application/json', 'Accept-Encoding': 'identity'}
_context = ssl.create_default_context()
try:
    import xbmcvfs
    _context.load_verify_locations(xbmcvfs.translatePath('special://xbmc/system/certs/cacert.pem'))
except (ImportError, OSError, TypeError):
    pass


def open_url(url, data=None, timeout=10):
    request = Request(url) if isinstance(url, str) else url
    for name, value in _HEADERS.items():
        if not request.has_header(name.capitalize()):
            request.add_header(name, value)
    return urlopen(request, data=data, timeout=timeout, context=_context)

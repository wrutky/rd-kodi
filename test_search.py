import sys
import runpy
from unittest.mock import MagicMock, patch
from xml.etree import ElementTree
sys.path.insert(0, 'plugin.video.rdsearch')
import library as lib

for name in ['addon.xml','resources/settings.xml']:
    ElementTree.parse('plugin.video.rdsearch/'+name)
assert lib.matches('Ocean.Film.4K.mkv', 2e9, 'film ocean', '2160p', 2, 2)
assert not lib.matches('Ocean.720p', 2e9, '', '1080p', 0, 0)
assert not lib.matches('Ocean', 3e9, '', 'Any', 0, 2)
assert not lib.matches('Ocean', 0, '', 'Unknown', 1, 0)
with patch.object(lib,'api',side_effect=[[{}]*100,[{}]]) as api:
    assert len(list(lib.records('test','downloads'))) == 101
    assert api.call_args.args[1].endswith('offset=100')
mods = {key: MagicMock() for key in ['xbmcaddon','xbmcgui','xbmcplugin']}
mods['xbmc'] = MagicMock()
mods['xbmcaddon'].Addon.return_value.getSetting.side_effect = lambda key: 'test' if key == 'token' else ''
plugin = mods['xbmcplugin']
dialog = mods['xbmcgui'].Dialog.return_value
dialog.input.side_effect = ['Ocean','1','3']
dialog.select.return_value = 2
info = dict(files=[dict(path='/Ocean.1080p',selected=1,id=2,bytes=2e9)],links=['link'])
with patch.dict(sys.modules,mods), patch.object(lib,'api',side_effect=[
        [dict(filename='Ocean.1080p', status='downloaded',bytes=2e9,id='A')],
        info,info,dict(download='https://example.org/video')]):
    for query in ['?source=torrents','?torrent=A','?play=A&file=2']:
        sys.argv = ['plugin://plugin.video.rdsearch/', '1',query]
        runpy.run_path('plugin.video.rdsearch/main.py')
    assert plugin.addDirectoryItem.call_count == 2
    assert plugin.setResolvedUrl.call_args.args[1] is True
print('Checks passed')

mods['xbmc'] = MagicMock()
with patch.dict(sys.modules,mods):
    import controls
    state = dict(subtitles=[dict(index=3,language='eng')], subtitleenabled=False,
                 audiostreams=[dict(index=0),dict(index=4)], currentaudiostream=dict(index=0))
    actions = []
    def rpc(method, **params):
        if method == 'Player.GetActivePlayers':
            return [dict(type='video',playerid=1)]
        if method == 'Player.GetProperties':
            return state
        if method == 'Application.GetProperties':
            return dict(muted=False)
        actions.append((method,params))
    dialog.select.side_effect = [0,1,0,0,1,1,2,3]
    with patch.object(controls,'call',side_effect=rpc):
        controls.controls()
    assert actions == [('Player.SetSubtitle', dict(playerid=1,subtitle=3,enable=True)),
                       ('Player.SetSubtitle',dict(playerid=1,subtitle='off')),
                       ('Player.SetAudioStream',dict(playerid=1,stream=4)),
                       ('Application.SetMute',dict(mute=True))]
    mods['xbmc'].executebuiltin.assert_called_once_with('ActivateWindow(fullscreenvideo)')
print('Playback controls passed')

with patch.dict(sys.modules, mods):
    import rd_auth
from urllib.error import HTTPError
account = MagicMock()
saved = {'token':'manual'}
account.getSetting.side_effect = lambda key: saved.get(key,'')
account.setSetting.side_effect = saved.__setitem__
progress = rd_auth.xbmcgui.DialogProgress.return_value
progress.iscanceled.return_value = False
rd_auth.xbmc.Monitor.return_value.waitForAbort.return_value = False
device = dict(device_code='device',user_code='display',interval=1,expires_in=120)
reply = dict(access_token='access',refresh_token='refresh',expires_in=3600)
with patch.object(rd_auth,'request',side_effect=[device,HTTPError('',403,'',{},None),
        dict(client_id='client',client_secret='secret'),reply,dict(reply,access_token='new')]) as req:
    assert rd_auth.token(account) == 'manual'
    assert rd_auth.authorize(account) == 'access'
    assert rd_auth.token(account) == 'access' and not saved['token']
    with patch.object(rd_auth.time,'time',return_value=rd_auth.time.time()+3601):
        assert rd_auth.token(account) == 'new'
        assert req.call_args.kwargs['code']=='refresh'
    progress.close.assert_called_once()
progress.iscanceled.return_value = True
with patch.object(rd_auth,'request',return_value=device):
    assert rd_auth.authorize(account) is None
    assert rd_auth.token(account)=='new'
print('Device sign-in, refresh, cancellation and fallback passed')

import io
import json
with patch.dict(sys.modules, mods):
    import artwork
sys.modules["artwork"] = artwork
from urllib.parse import urlsplit

movie = 'Metropolis.1927.1080p.mkv'
series = 'Planet.Earth.2006.S01E02.720p.mkv'
assert artwork.identify(movie) == ('movie', 'Metropolis', '1927')
assert artwork.identify(series) == ('series', 'Planet Earth', '2006')
assert artwork.identify('2001.A.Space.Odyssey.1968.4K.mkv')[1:] == ('2001 A Space Odyssey', '1968')
local = {'result':{'movies':[{'title':'Metropolis','year':1927,'art':{'poster':'local.jpg'}}]}}
with patch.object(artwork.xbmc, 'executeJSONRPC', return_value=json.dumps(local)), patch.object(artwork,'urlopen') as fetch:
    assert artwork.thumbnails([movie, series], False) == {movie:'local.jpg',series:None}
    assert artwork.thumbnails([movie], True)[movie] == 'local.jpg'
    fetch.assert_not_called()

poster = 'https://image.tmdb.org/t/p/w500/poster.jpg'
def response(*years):
    return io.BytesIO(json.dumps({'metas':[
        dict(name='Planet Earth', releaseInfo=year, type='series',
             poster=poster if year=='2006' else poster.replace('poster','other'))
        for year in years]}).encode())
with patch.object(artwork,'urlopen',side_effect=[response('2006','1986'),response('2006','1986'),OSError()]) as fetch:
    assert artwork.thumbnails([series], True)[series] == poster
    fetch.assert_called_once_with('https://v3-cinemeta.strem.io/catalog/series/top/search=Planet%20Earth.json',timeout=3)
    assert artwork.online_poster(('series','Planet Earth','')) is None
    assert artwork.online_poster(artwork.identify(movie)) is None

plugin.reset_mock()
entries = mods['xbmcgui'].ListItem.return_value
entries.reset_mock()
dialog.input.side_effect=['','0','0']
dialog.select.side_effect=None
dialog.select.return_value=0
rows = [dict(filename=series, id=str(i), filesize=123) for i in range(25)]
settings = mods['xbmcaddon'].Addon.return_value
with patch.dict(sys.modules,mods), patch.object(lib,'api',return_value=rows), \
        patch.object(settings,'getSetting',side_effect=lambda k: {'token':'test','online_posters':'true'}.get(k,'')), \
        patch.object(artwork,'urlopen',side_effect=[response('2006'),response('2006')]) as fetch:
    sys.argv = ['plugin://plugin.video.rdsearch/', '1','?source=downloads']
    runpy.run_path('plugin.video.rdsearch/main.py')
    assert plugin.addDirectoryItem.call_count == 25
    entries.setArt.assert_any_call({'icon':poster,'thumb':poster,'poster':poster})
    sys.argv[2] = '?' + urlsplit(plugin.addDirectoryItem.call_args.args[1]).query
    assert 'offset=24' in sys.argv[2]
    runpy.run_path('plugin.video.rdsearch/main.py')
    assert plugin.addDirectoryItem.call_count == 26 and fetch.call_count == 2
    assert 'play=24' in plugin.addDirectoryItem.call_args.args[1]
print('Kodi library art, optional poster lookup, fallback, deduplication and paging passed')

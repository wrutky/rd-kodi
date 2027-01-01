"""Run without Kodi: python3 -B test_home.py"""
import io
import json
import runpy
import sys
import xml.etree.ElementTree as ET
from unittest.mock import MagicMock, patch

sys.path.insert(0, 'plugin.video.rdsearch')
xbmc, gui, addon_module, plugin = (MagicMock() for _ in range(4))
gui.WindowXMLDialog = object
sys.modules.update(xbmc=xbmc, xbmcgui=gui, xbmcaddon=addon_module, xbmcplugin=plugin)
import catalog
import releases
feeds_off = patch.object(releases, "cached", return_value=[])
feeds_off.start()
import home
import profiles
import library

skin = ET.parse('plugin.video.rdsearch/resources/skins/Default/1080i/RDHome.xml')
assert {int(node.get('id')) for node in skin.findall('.//control[@id]')} == {10,11,112,100,200,300}
dialog = gui.Dialog.return_value
addon = addon_module.Addon.return_value
prefs = {'token':'test'}
addon.getSetting.side_effect = lambda name: prefs.get(name,'')
addon.setSetting.side_effect = prefs.__setitem__
dialog.input.side_effect = AssertionError('Profiles should not prompt for a password')
dialog.select.return_value = 7
assert profiles.profile(addon) == {'age':12, 'files':[]}
profiles.save(addon,None)
assert profiles.profile(addon) is None
profiles.configure(addon,dialog,None)
family = profiles.profile(addon)
assert family == dict(age=7, files=[])
profiles.save(addon, dict(family, hash='obsolete', salt='obsolete'))
assert profiles.profile(addon)==family and 'obsolete' not in prefs['family']
assert profiles.permitted('TV-Y7',7) and not profiles.permitted('TV-Y7',6)
assert profiles.permitted('Rated PG-13',13) and not profiles.permitted('PG-13',12)
for value in ['TV-MA','NC-17','R','',None,'Not Rated','N/A','PG-13 / R','8.6']:
    assert not profiles.permitted(value,17)
with patch.object(profiles,'urlopen',return_value=io.BytesIO(json.dumps(
        dict(Response='True', Rated='PG', Type='movie',Title='Example',Year='2022')).encode())) as lookup:
    assert profiles.public_rating('sample','Example.2022.1080p.mkv')==('Example (2022)','PG')
    assert '1080p' not in lookup.call_args.args[0]
print('PIN-free setup, migration, age boundaries, unknown ratings and OMDb passed')

def local(method, **params):
    if method.endswith('GetMovies'):
        return {'movies':[dict(movieid=n, title=t, year=2020, genre=['Comedy'],mpaa=age)
                         for n,(t,age) in enumerate([('Pip','G'),('Too old','PG-13'),('No rating','')],1)]}
    return {'tvshows':[dict(tvshowid=20, title='Bunnies',mpaa='TV-Y7',genre=['Animation'])]}

def records(token,source):
    if source=='torrents':
        return [dict(id='A',filename='Pip.2020.2160p.mkv'),dict(id='B',filename='Another.S01.720p')]
    return [dict(id='D',filename='Pip.2020.1080p.mkv')]

with patch.object(catalog,'rpc',side_effect=local), patch.object(catalog,'records',side_effect=records):
    rows,warnings=catalog.shelves('token',False,False)
    assert not warnings
    rows=dict(rows)
    assert len(rows['4K & above'])==1 and len(rows['My TV shows'])==2
    assert len(rows['My movies'][0]['sources'])==3
    assert 'Comedy' in rows
    with patch.object(catalog,'public_catalog',side_effect=lambda kind:[
        catalog.card(kind,'Pip','2020',rating='8.5'),catalog.card(kind,'Pip','1930')]):
        discover,warnings=catalog.shelves('token',True,False)
        assert not warnings and len(dict(discover)['Also in my library'])==1
        assert not dict(discover)['Popular movies'][1]['sources']
    family['files']=[dict(selection={'play':'A','file':'3'},name='Clip.1080p.mkv',age=7),
                     dict(selection={'play':'B','file':'2'},name='Older.mkv',age=11)]
    with patch.object(catalog,'public_catalog',side_effect=AssertionError), patch.object(catalog,'records',side_effect=AssertionError):
        kids,warnings=catalog.shelves('token',True,False,family)
        assert not warnings
        assert dict(kids)['Picks for you']
        assert all(profiles.permitted(c.get('certificate'), 7) for _,row in kids for c in row if c.get('kids_dmm'))
        kids=[(h,g) for h,g in kids if not g[0].get('kids_dmm')]
        assert {c['name'] for _,group in kids for c in group}=={'Pip','Bunnies','Clip'}
        assert dict(kids)['My movies'][0]['sources']==[('movieid',1,'Kodi library')]
    panel=home.Home()
    panel.heading='KIDS'
    panel.groups=kids
    controls={n:MagicMock() for n in (10,11,112,100,200,300)}
    panel.getControl=controls.__getitem__
    panel.setFocusId=MagicMock()
    panel.setProperty=MagicMock()
    panel.close=MagicMock()
    controls[100].getSelectedPosition.return_value=0
    panel.onInit()
    panel.move(1)
    assert panel.row==1
    panel.move(-1)
    with patch.object(home.TVDialog,'select',return_value=0):
        panel.onClick(100)
    assert panel.chosen=={'movieid':1}
    controls[100].getSelectedPosition.return_value=1
    with patch.object(home.TVDialog,'select',return_value=0):
        panel.onClick(100)
    assert panel.chosen==dict(play='A',file='3',approved_name='Clip.1080p.mkv')
print('Shelves, source matching, Kids isolation, navigation and playback selection passed')

def run(query):
    sys.argv=['plugin://plugin.video.rdsearch/', '1',query]
    return runpy.run_path('plugin.video.rdsearch/main.py')


with patch.object(library,'api',side_effect=AssertionError), patch.object(home,'open_home') as opened:
    with patch.object(home,'pick_profile',return_value=None):
        run('')
    assert plugin.addDirectoryItem.call_count == 0
    assert not run('?home=kids&source=downloads')['success']
    opened.assert_not_called()
    opened.return_value=None
    with patch.object(home,'pick_profile',return_value='adults'):
        run('')
        assert opened.call_args.args[-1] is None
    dialog.input.assert_not_called()
    run('?home=kids')
    assert opened.call_args.args[-1]['age']==7
    resolver = opened.call_args.args[-2]
with patch.object(library,'api',return_value=[dict(id='D',filename='Other.mkv',download='https://example.org/')]):
    try:
        resolver(dict(play='D',source='downloads',approved_name='Safe.mkv'))
        raise AssertionError
    except RuntimeError:
        pass
print('Trust-based Adults, Kids routing and changed-file rejection passed')

# Public charts survive an outage and never persist library matches.
import tempfile
with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules, xbmcvfs=MagicMock()):
    sys.modules['xbmcvfs'].translatePath.return_value = folder
    with patch.object(catalog, 'urlopen', side_effect=OSError('offline')):
        warnings = []
        heading, picks = catalog.catalog_rows('movie', warnings)
        assert picks and heading == 'Movie picks' and warnings == ['Using offline picks']
    with patch.object(catalog, 'rpc', side_effect=local), patch.object(catalog,'public_catalog',
            side_effect=lambda kind: [catalog.card(kind, 'Pip', '2020')]):
        groups, warnings = catalog.shelves(None, 'home', False)
        assert dict(groups)['Popular movies'][0]['sources'] and not warnings
    with patch.object(catalog, 'public_catalog', return_value=[]):
        heading, cached = catalog.catalog_rows('movie', warnings)
        assert warnings == ['Using saved charts'] and cached[0]['name'] == 'Pip'
        assert cached[0]['sources'] == [] and isinstance(cached[0]['qualities'], set)
        with open(folder + '/chart-series.json', 'w') as f:
            f.write('{')
        warnings = []
        heading, picks = catalog.catalog_rows('series', warnings)
        assert picks and heading == 'TV picks' and warnings == ['Using offline picks']
print('Offline picks, damaged cache recovery and private source isolation passed')

import dmm_bridge as dmm
movie = catalog.metadata_card(dict(id='tt1234567', name='Example', type='movie'))
assert movie['imdb']=='tt1234567'
assert dmm.imdb_id(None, 'https://images.metahub.space/poster/small/tt1234567/img')=='tt1234567'
chooser = MagicMock()
with patch.object(dmm, 'installed', return_value=True), patch.object(xbmc,'executebuiltin') as run_plugin:
    dmm.search(movie, chooser, True)
    dmm.search(dict(movie, imdb='tt1234567&other=1'), chooser, False)
    run_plugin.assert_not_called()
    dmm.search(movie, chooser, False)
    run_plugin.assert_called_once_with('RunPlugin(plugin://plugin.video.dmm/?action=play&kind=movie&id=tt1234567&choose=1)')
    run_plugin.reset_mock()
    videos = [dict(season=s,episode=n) for s,n in [(10,1),(2,10),(2,2),(2,2)]]
    with patch.object(dmm,'open_url',return_value=io.BytesIO(json.dumps(dict(meta=dict(videos=videos))).encode())):
        chooser.select.side_effect=[0,1]
        dmm.search(dict(movie,kind='series'),chooser,False)
        assert chooser.select.call_args_list[0].args[1]==['Season 2','Season 10']
        assert chooser.select.call_args_list[1].args[1]==['S02E02','S02E10']
        assert 'kind=series&id=tt1234567&choose=1&season=2&episode=10' in run_plugin.call_args.args[0]
    run_plugin.reset_mock()
    with patch.object(dmm,'installed',return_value=False):
        dmm.search(movie,chooser,False)
        chooser.ok.assert_called_once()
        run_plugin.assert_not_called()
print('DMM routes, episode order, setup, invalid IDs and Kids isolation passed')

for age in (0,6,7,9,10,12,13,17):
    groups=dict(catalog.kids_picks(age))
    assert groups['Family movie night'] and groups['Cartoons and shows']
    titles={c['imdb']:c for group in groups.values() for c in group}
    assert all(profiles.permitted(c['certificate'],age) and c['kids_dmm'] for c in titles.values())
    assert ('tt0417299' in titles)==(age>=7)
    assert ('tt8688814' in titles)==(age>=10)
with patch.object(dmm,'installed',return_value=True), patch.object(xbmc,'executebuiltin') as launch:
    pick=titles['tt0114709']
    dmm.search(dict(pick,certificate='PG'),chooser,True,7)
    dmm.search(dict(pick,certificate='Unknown'),chooser,True,17)
    dmm.search(movie,chooser,True,17)
    launch.assert_not_called()
    dmm.search(pick,chooser,True,7)
    launch.assert_called_once_with('RunPlugin(plugin://plugin.video.dmm/?action=play&kind=movie&id=tt0114709&choose=1)')
print('Age-based Kids collections and DMM eligibility passed')

from controls import library_audio, track_label
tracks = dict(streamdetails=dict(audio=[dict(language=l) for l in ('jpn','eng','jpn','und')]))
with patch.object(xbmc,'convertLanguage',side_effect={'eng':'English','jpn':'Japanese'}.get):
    assert library_audio(tracks) == 'Japanese, English, Unknown'
    assert library_audio({}) == ''
    assert track_label(dict(index=1, language='jpn',codec='aac'))=='2. Japanese · aac'
    with patch.object(catalog, 'rpc',return_value=dict(movies=[dict(tracks,title='Demo',movieid=4)])):
        demo = next(catalog.local_catalog('movie'))
        assert 'Japanese, English' in home.details(demo) and 'English' in demo['sources'][0][2]
adult_anime=catalog.anime_picks()
assert len({c['imdb'] for c in adult_anime})==len(adult_anime)==35
kids_anime = catalog.anime_picks(12)
assert all(profiles.permitted(c['certificate'],12) and c['kids_dmm'] for c in kids_anime)
assert {'Pokémon','Spirited Away'} <= {c['name'] for c in kids_anime}
assert not {'Death Note','Akira','Princess Mononoke'} & {c['name'] for c in kids_anime}
panel.groups=catalog.kids_picks(12)
panel.kids=True
panel.onInit()
controls[300].getSelectedPosition.return_value=panel.tabs.index('Anime')
panel.navigate()
assert [g[0] for g in panel.groups[:2]]==['Anime movies','Anime series']
assert all(c in kids_anime for _,rows in panel.groups for c in rows)
print('Anime tab, age filtering, scanned audio languages and track names passed', len(kids_anime))

import czech
for code in ('cs', 'ces', 'cze', 'CS-cz', 'Czech', 'čeština'):
    assert czech.tagged({'streamdetails':{'audio':[{'language':code}]}})
for code in ('sk', 'eng', 'und', '', 'cz', None):
    assert not czech.tagged({'streamdetails':{'audio':[{'language':code}], 'subtitle':[{'language':'cs'}]}})
assert not czech.rd_audio({'details':{'subtitles':[{'lang':'Czech'}]}})
def media(code):
    return {'details':{'audio':{'1':{'lang_iso':code}}}}
def cz_rpc(method, **kwargs):
    if method.endswith('GetMovies'):
        return dict(movies=[dict(movieid=i,title='Test',streamdetails=dict(audio=[dict(language=lang)]))
                            for i,lang in enumerate(['eng','cze'])])
    if method.endswith('GetEpisodes'):
        return dict(episodes=[dict(episodeid=i,tvshowid=1 if i<3 else 2,season=1,episode=i,
                                   streamdetails=dict(audio=[dict(language=lang)]))
                              for i,lang in enumerate(['ces','eng','und','eng'],1)])
    return dict(tvshows=[dict(tvshowid=i,title='Series '+str(i)) for i in (1,2)])
downloads=[dict(id=n,filename='Dub.2025.'+n+'.mkv',download='https://example.org/test') for n in ('1','2')]
gui.Window.return_value.getProperty.return_value=''
gui.DialogProgress.return_value.iscanceled.return_value=False
with patch.object(catalog,'rpc',side_effect=cz_rpc),patch.object(czech,'rpc',side_effect=cz_rpc), \
     patch.object(czech,'records',return_value=downloads), patch.object(czech,'api',side_effect=[media('eng'),media('cs')]), \
     patch.object(czech,'online_metadata',return_value=None) as posters:
    groups,alerts=czech.shelves('test',True)
    assert not alerts and posters.call_count==1
    movies,series=groups[0][1],groups[1][1]
    assert [s[1] for m in movies for s in m['sources']]==[1,'2']
    assert len(series)==1 and series[0]['name']=='Series 1'
    panel.cz=True
    panel.kids=False
    panel.groups=groups
    panel.onInit()
    assert panel.tabs==['Home','Movies','TV shows','Genres','Search','Profiles']
    with patch.object(home,'rpc',side_effect=cz_rpc):
        chooser=MagicMock()
        chooser.select.side_effect=[0,0]
        assert panel.series(series[0],chooser)==dict(episodeid=1)
        assert len(chooser.select.call_args.args[1])==1
print('Czech profile, mixed copies, episode tags and subtitle exclusion passed')

# DMM starts a separate player while the catalog dialog is still modal.
class TestPlayer:
    def isPlayingVideo(self):
        return self.video

with patch.object(xbmc, 'getCondVisibility', return_value=False), patch.object(xbmc, 'Player', TestPlayer), patch.object(xbmc, 'executebuiltin') as command:
    window = MagicMock()
    window.video_started = False
    watcher = home.watch_playback(window)
    window.close.assert_not_called()
    watcher.video = False
    watcher.onAVStarted()
    window.close.assert_not_called()
    command.assert_not_called()
    watcher.video = True
    watcher.onAVStarted()
    window.close.assert_called_once_with()
    command.assert_called_once_with('ActivateWindow(fullscreenvideo)')
print('Video startup releases the catalog and requests fullscreen playback')

import search_history as history
for n in range(22):
    history.remember(addon, 'adults', 'Film ' + str(n))
history.remember(addon, 'adults', ' FILM 5 ')
history.remember(addon, 'adults', '  ')
terms = history.recent(addon, 'adults')
assert len(terms) == 20 and terms[:2] == ['FILM 5', 'Film 21'] and 'Film 5' not in terms
assert history.recent(addon, 'kids') == history.recent(addon, 'czech') == []
history.remember(addon, 'czech', 'Český film')
history.remember(addon, 'kids', 'Ponyo')
history.remember(addon, 'kids', 'Totoro')
keyboard, menu = MagicMock(), MagicMock()
def prompt():
    return history.prompt(addon, 'kids', keyboard, menu, 'Search')
menu.select.side_effect = [2, 3, 0, -1]
assert prompt() == 'Ponyo'
assert prompt() is None and history.recent(addon, 'kids') == ['Ponyo']
menu.select.side_effect = [3, -1, 3]
keyboard.yesno.side_effect = [False, True]
assert prompt() is None and history.recent(addon, 'kids') == ['Ponyo']
assert prompt() is None and history.recent(addon, 'kids') == []
assert history.recent(addon, 'adults') == terms
assert history.recent(addon, 'czech') == ['Český film']
prefs['search_kids'] = 'bad json'
keyboard.input.return_value = '  New title  '
assert prompt() == 'New title'
print('History limit, reuse, deletion, confirmation, profile isolation and recovery passed')

feeds_off.stop()
from datetime import date
today = date(2026, 12, 12)
def released(n, kind, day, score):
    return dict(name='Title '+str(n), type=kind, imdb_id='tt123456'+str(n), released=day,
                moviedb_id=n, popularities={'trakt':score})
data = [released(1,'movie','2026-12-10',10), released(2,'movie','2026-12-11',3),
        released(3,'movie','2026-12-18',500), released(4,'series','2026-12-03',8)]
html = """<td class='reldate past'>Tuesday December 8, 2026</td>
<td class='dvdcell'><img alt='Title 2 DVD Release Date'><a href='https://www.imdb.com/title/tt1234562/'>IMDb</a><a>DVD</a></td>
<td class='dvdcell'><img alt='Title 1 DVD Release Date'><a href='https://www.imdb.com/title/tt1234561/'>IMDb</a><a>Blu-ray</a></td>
<td class='reldate'>Tuesday December 15, 2026</td>
<td class='dvdcell'><img alt='Title 3 DVD Release Date'><a href='https://www.imdb.com/title/tt1234563/'>IMDb</a><a>DVD</a></td>"""
feeds = dict(movie=data[:3], series=data[3:], cinema=[dict(id='2'),dict(id='3')], dvd=releases.parse_dvd(html))
chart = dict(releases.rows([], feeds, today, catalog.metadata_card))
assert [c['name'] for c in chart['Recent movies']] == ['Title 2','Title 1']
assert [c['name'] for c in chart['Trending movies']] == ['Title 1','Title 2']
assert chart['Trending TV shows'] == chart['Recent TV shows'] and len(chart)==6
for label in ['New on DVD','New in cinemas']:
    assert [c['name'] for c in chart[label]] == ['Title 2']
assert 'DVD 2026-12-08' in home.details(chart['New on DVD'][0])
with patch.object(releases,'open_url',side_effect=OSError('offline')):
    assert releases.premieres('movie') == [] and releases.cinemas() == []
print('Trending order, release dates, DVD formats, cinema IDs and offline handling passed')

import cz_sources
with patch.object(catalog, 'rpc', return_value={}), patch.object(czech, 'rpc', return_value={}):
    cz_rows, errors = czech.shelves(None, False)
assert not errors and len({c['imdb'] for _, row in cz_rows for c in row}) == 89
assert all(c['imdb'] and not c.get('czech') for _, row in cz_rows for c in row)
for term in ('Pelisky', 'Pelíšky', 'Cosy Dens'):
    assert home.search_titles(cz_rows, term)[0]['imdb'] == 'tt0167331'
base = cz_sources.ORIGIN + '/api/stremio/fixture'
streams = [dict(name='1080p', title='CZ subtitles', url=base + '/play/file' + str(i),
                behaviorHints=dict(audioLanguages=codes)) for i,codes in
           enumerate([[], ['eng'], ['fre'], ['eng','ces'], ['cs-CZ']])]
streams.append(dict(name='fake',url='https://example.org/play/file',behaviorHints=dict(audioLanguages=['cs'])))
options = cz_sources.choices(base, streams)
assert [r[0] for r in options] == [0,0,1,2,2]
assert options[0][2].endswith('file3') and options[2][2].endswith('file1')
assert options[3][1].startswith('Unconfirmed')
prefs.update(cz_cast='true',link=json.dumps(dict(accounts=[dict(service='rd',addon=base)])))
with patch.object(cz_sources,'open_url',return_value=io.BytesIO(json.dumps(dict(streams=streams)).encode())) as request, \
     patch.object(xbmc, 'Player') as player:
    picker = MagicMock()
    picker.select.return_value = 0
    selection = cz_sources.pick(addon,dict(kind='series',id='tt1234567',season=2,episode=3),picker,'Title')
    assert request.call_args.args[0] == base + '/stream/series/tt1234567:2:3.json'
    assert selection['cast'] == options[0][2]
    player.return_value.play.assert_not_called()
with patch.object(xbmc,'Monitor') as monitor, patch.object(czech,'rpc') as rpc:
    monitor.return_value.waitForAbort.return_value=False
    rpc.side_effect=[[dict(type='video',playerid=1)],dict(audiostreams=[dict(index=1,language='eng')],
                      currentaudiostream=dict(language='deu')), {}]
    czech.select_audio()
    rpc.assert_called_with('Player.SetAudioStream',playerid=1,stream=1)
print('Czech discovery, search aliases, source priority and English fallback passed')

# Adult controls use the same paired RD endpoint, independently of Czech consent.
prefs['adult_cast'] = 'true'
sample = [dict(s, name=name) for s,name in zip(streams, [
    '4K • 12.3 GB', '720p • 930 MB', 'unknown', '1080p • 2 GB'])]
items = cz_sources.choices(base, sample, 'Any')
assert [row[2][-1] for row in cz_sources.ordered(items,'Small files',0,0)] == list('1302')
assert [row[2][-1] for row in cz_sources.ordered(items,'Best resolution',0,0)] == list('0312')
assert cz_sources.ordered(items,'DMM order',3,1080) == [items[3]]
assert cz_sources.choices(base, sample, 'English')[0][2] == items[1][2]
assert cz_sources.choices(base, sample, 'Czech')[0][2] == items[3][2]
def response(rows):
    return io.BytesIO(json.dumps(dict(streams=rows)).encode())
params = dict(kind='movie',id='tt1234567')
picker = MagicMock()
picker.select.side_effect = [0,0,1,5,1,1,3]
with patch.object(cz_sources,'open_url',side_effect=[response(sample),response(sample[2:]),OSError()]) as fetch, \
     patch.object(cz_sources.time,'monotonic',side_effect=[0,0,6,6,12,12]):
    assert cz_sources.pick(addon,params,picker,'Test',False)['cast'] == items[3][2]
    assert fetch.call_count == 3
picker.select.side_effect = [1,-1]
with patch.object(cz_sources,'open_url',return_value=response([])) as fetch:
    assert cz_sources.pick(addon,params,picker,'Test',False) is True
    assert fetch.call_count == 1
with patch.object(dmm,'installed',return_value=True), patch.object(xbmc,'executebuiltin') as launch, \
     patch.object(dmm,'episode_choice',return_value=dict(season=1,episode=4)), \
     patch.object(cz_sources,'open_url',return_value=response([])), patch.object(xbmc,'Monitor') as monitor:
    monitor.return_value.waitForAbort.return_value=False
    picker.select.side_effect=[2]
    dmm.search(dict(movie,kind='series'),picker,False,addon=addon)
    assert 'action=cast&kind=series&id=tt1234567&choose=1&season=1&episode=4' in launch.call_args.args[0]
print('Adult sorting, size and resolution filters, refresh, cooldown and DMM phone handoff passed')

import providers
comet = 'https://comet.example/api/private'
mf = 'https://media.example/private'
extra = {'Comet':comet,'MediaFusion':mf}
comet_item = dict(name='[RD C] 1080p',url=comet+'/playback/abcd/0/1/1/2',
                  behaviorHints=dict(videoSize=2**31,cometKodiMetaV1=dict(languages=['cs'])))
mf_item = dict(name='720p',url='https://media.example/streaming_provider/private/playback/rd/abcd/1/2')
def lookup(url,timeout):
    assert '/stream/series/tt1234567:1:2.json' in url
    if url.startswith(comet):
        assert url.endswith('?kodi=1')
        return response([comet_item,comet_item,dict(url='plugin://unsafe'),dict(infoHash='x')])
    if url.startswith(mf):
        return response([mf_item,dict(url='https://media.example.evil/playback/unsafe')])
    return response(streams)
params=dict(kind='series',id='tt1234567',season=1,episode=2)
picker=MagicMock()
picker.select.side_effect=[8]
with patch.object(cz_sources,'open_url',side_effect=lookup):
    selected=cz_sources.pick(addon,params,picker,'Test',False,extra)
    assert selected['cast']==comet_item['url']
    caption,rows,summary=picker.select.call_args.args
    assert '7 of 7' in summary and 'Czech' in rows[8] and '2.00 GB' in rows[8]
    assert 'MediaFusion' in rows[9] and 'private' not in str(rows)
    picker.select.side_effect=[3]
    assert cz_sources.pick(addon,params,picker,'Test',False,extra,False)['cast']==mf_item['url']
with patch.object(cz_sources,'open_url',side_effect=lambda url,timeout: lookup(url,timeout)
                  if url.startswith(mf) else (_ for _ in ()).throw(OSError())):
    picker.select.side_effect=[2]
    assert cz_sources.pick(addon,params,picker,'Test',False,extra,False)['cast']==mf_item['url']
assert not any(providers.valid(u) for u in ['http://host/key','https://user@host/key','plugin://host','https://host/key|header'])
prefs.update(provider_comet=comet,provider_mediafusion=mf)
assert providers.configured(addon)==extra
with patch.object(providers,'configured') as config, patch.object(dmm,'installed',return_value=True):
    dmm.search(pick,chooser,True,7,addon)
    config.assert_not_called()
print('Three providers, seven unique results, URL validation, partial outage and Kids isolation passed')
prefs.update(provider_comet='', provider_mediafusion='')
settings_dialog=MagicMock()
settings_dialog.select.side_effect=[0,1,-1]
with patch.object(providers,'linked',return_value=comet), patch.object(gui.Dialog.return_value,'yesno',return_value=True):
    providers.configure(addon,settings_dialog)
    assert providers.configured(addon)=={'Comet':comet}
    assert prefs['provider_comet']=='linked'
settings_dialog.select.side_effect=[0,3,1,2,-1]
with patch.object(gui.Dialog.return_value,'input',return_value=mf+'/manifest.json'), patch.object(gui.Dialog.return_value,'yesno',return_value=True):
    providers.configure(addon,settings_dialog)
    assert providers.configured(addon)=={'MediaFusion':mf}
print('Linked setup, disconnect and private manifest setup passed')

import comet_pair
from urllib.error import HTTPError
start = dict(code='1234abcd', expires_in=300)
with patch.object(gui.Dialog.return_value,'yesno',return_value=True), patch.object(xbmc,'Monitor') as monitor, \
     patch.object(gui,'DialogProgress') as progress, patch.object(comet_pair,'read') as read:
    monitor.return_value.waitForAbort.return_value=False
    progress.return_value.iscanceled.return_value=False
    read.side_effect=[start,HTTPError('',404,'pending',{},None),dict(secret_string='sample=',stremio_api_prefix='/api/')]
    settings_dialog.select.side_effect=[0,0,-1]
    providers.configure(addon,settings_dialog)
    paired=comet_pair.HOST+'/api/sample='
    assert providers.configured(addon)['Comet']==paired
    assert read.call_args.args[0].endswith('/kodi/get_manifest/1234abcd')
    for data in [dict(secret_string=''),dict(secret_string='bad?key'),dict(secret_string='ok',stremio_api_prefix='../')]:
        read.side_effect=[start,data]
        comet_pair.connect(addon,settings_dialog)
        assert prefs['provider_comet']==paired
    progress.return_value.iscanceled.return_value=True
    read.side_effect=[start]
    comet_pair.connect(addon,settings_dialog)
    assert prefs['provider_comet']==paired and progress.return_value.close.call_count==5
with patch.object(providers.xbmcaddon,'Addon') as source:
    source.return_value.getSetting.side_effect={'base_url':'https://example.org/', 'secret_string':'','stremio_api_prefix':''}.get
    assert not providers.linked('Comet',settings_dialog)
    assert 'no saved configuration' in settings_dialog.ok.call_args.args[1]
print('Comet phone pairing, pending response, cancellation, invalid config and empty Kodi settings passed')

# MediaFusion shares the TV flow but uses its own endpoints and optional server key.
mf_host = comet_pair.MEDIA
with patch.object(gui.Dialog.return_value,'yesno',return_value=True), patch.object(xbmc,'Monitor') as monitor, \
     patch.object(gui,'DialogProgress') as progress, patch.object(comet_pair,'read') as read, \
     patch.object(gui.Dialog.return_value,'input',return_value='server-fixture'):
    monitor.return_value.waitForAbort.return_value=False
    progress.return_value.iscanceled.return_value=False
    read.side_effect=[HTTPError('',401,'auth',{},None),dict(code='eab123',expires_in=300),
                      HTTPError('',404,'pending',{},None),dict(secret_string='profile-123')]
    settings_dialog.select.side_effect=[1,0,0,1,-1]
    providers.configure(addon,settings_dialog)
    first,second,pending,success=[call.args[0] for call in read.call_args_list]
    assert first.full_url==mf_host+'/api/v1/kodi/generate-setup-code' and first.data==b'""'
    assert 'server-fixture' not in str(first.header_items())
    assert 'server-fixture' in second.unredirected_hdrs.values() and 'server-fixture' not in second.headers.values()
    assert pending==success==mf_host+'/api/v1/kodi/get-manifest/eab123'
    assert prefs['provider_mediafusion']==mf_host+'/profile-123' and 'server-fixture' not in str(prefs)
    assert prefs['provider_comet']==paired
with patch.object(gui.Dialog.return_value,'yesno',return_value=True), \
     patch.object(comet_pair,'open_url',return_value=io.BytesIO(b'{"status_code":401,"detail":"Authentication required"}')), \
     patch.object(gui.Dialog.return_value,'input',return_value=mf+'/manifest.json'):
    settings_dialog.select.side_effect=[1,0,0,0,-1]
    providers.configure(addon,settings_dialog)
    assert providers.configured(addon)['MediaFusion']==mf
print('MediaFusion phone pairing, temporary key, pending status and manifest fallback passed')

import discover
def comedy(n,kind='movie'):
    return catalog.card(kind, 'Test '+str(n), genres=['Comedy'], imdb='tt%07d'%n)
with patch.object(discover,'page',side_effect=[([comedy(i) for i in range(50)],50),OSError(),
                                              ([comedy(49),comedy(50)],2)]) as fetch:
    genre=discover.Browse([], 'movie', 'Comedy', cz=True)
    visible=genre.take()+genre.take()+genre.take()
    assert len(visible)==50 and all(c['cz_pick'] for c in visible)
    assert not genre.take() and genre.failed and genre.more()
    assert [c['name'] for c in genre.take()]==['Test 50'] and not genre.more()
    assert [call.args[2] for call in fetch.call_args_list]==[0,50,50]
with patch.object(discover,'open_url',side_effect=AssertionError), patch.object(discover,'page',side_effect=AssertionError):
    for age in (0,7,12,17):
        for kind in ('movie','series'):
            kids=discover.Browse(catalog.kids_picks(age),kind,kids=True)
            rows=[]
            while kids.more():
                rows.extend(kids.take())
            assert rows and all(c['kind']==kind and profiles.permitted(c['certificate'],age) for c in rows)
            related=discover.Browse(catalog.kids_picks(age),kind,seed=rows[0],kids=True).take()
            assert all(c['imdb']!=rows[0]['imdb'] and discover.tags(rows[0]) & discover.tags(c)
                       and profiles.permitted(c['certificate'],age) for c in related)
seed,other,closest=comedy(1),comedy(2),comedy(3)
seed['genres'].append('Action')
closest['genres'].append('Action')
assert discover.Browse([('Test',[seed,other,closest,comedy(4,'series')])],'movie',seed=seed).take()==[closest,other]
with patch.object(discover,'open_url',return_value=io.BytesIO(json.dumps(dict(metas=[
        dict(type='series',id='tt1234567',name='Test',genres=['Comedy']),
        dict(type='series',id='tt1234568',name='Wrong',genres=['Drama'])])).encode())) as fetch:
    page,count=discover.page('series','Comedy',50)
    assert len(page)==1 and count==2 and '/series/top/genre=Comedy&skip=50.json' in fetch.call_args.args[0]
print('Genre pages, retry, deduplication, similarity, Czech priority and offline Kids restrictions passed')

def startup(times, paused=False, answer=False, prompt=False):
    player = MagicMock(finished=False, ready=False)
    player.getTime.side_effect = times
    player.isPlayingVideo.side_effect = [True] * (len(times) + int(answer)) + [False]
    with patch.object(xbmc, 'getCondVisibility', side_effect=lambda name: paused and name == 'Player.Paused'), \
         patch.object(home.time, 'monotonic', side_effect=[0, 40, 80]), \
         patch.object(xbmc, 'Monitor') as monitor, patch.object(gui, 'Dialog') as recovery:
        monitor.return_value.waitForAbort.return_value = False
        recovery.return_value.yesno.return_value = answer
        assert home.wait_for_video(player, False)
        assert recovery.return_value.yesno.call_count == int(prompt)
        assert player.stop.call_count == int(answer)

startup([0, 0], answer=True, prompt=True)
startup([RuntimeError(), RuntimeError()], prompt=True)
startup([0, 0], paused=True)
startup([30, 34])
formats = [(0, label, '') for label in ('4K HDR', '1080p x265', '1080p x264 2 GB',
                                        '720p H.264 900 MB', 'unknown', '1080p AVC 10bit')]
assert cz_sources.ordered(formats, 'TV compatibility', 0, 0)[:2] == [formats[3], formats[2]]
assert cz_sources.compatibility((0, 'Dolby Vision 2160p', '')) < cz_sources.compatibility((1, '720p AVC', ''))
print('Stalled startup, wait, pause, clock progress and TV compatibility sorting passed')

ranked = [(0, label, '') for label in ('1080p 20 GB', '2160p', '4K 2 GB', '1080p 800 MiB',
                                       '2160p 12 GiB', '720p 40 GB', '90 GB', '1080p', '4K 2 GB copy')]
ranked.append((1, '2160p 100 GB', ''))
sorter = MagicMock()
sorter.select.side_effect = [0, 4, 5]
defaults = ['Provider order', 'Any', 0, 0]
settings = cz_sources.filters(sorter, defaults[:], defaults)
assert settings[0] == cz_sources.QUALITY_SIZE
assert cz_sources.ordered(ranked, settings[0], 0, 0) == [ranked[i] for i in [4,2,8,1,0,3,7,5,6,9]]
assert cz_sources.ordered(ranked, settings[0], 10, 2160) == [ranked[2], ranked[8]]
print('Descending resolution and size, missing labels, stable ties, filters and language priority passed')

for language in ('Any', 'Czech'):
    menu = MagicMock()
    menu.select.side_effect = [1, -1, 5]
    defaults = ['Provider order', language, 0, 0]
    cz_sources.filters(menu, defaults[:], defaults)
    assert ('Czech' in menu.select.call_args_list[1].args[1]) == (language == 'Czech')
    sources = cz_sources.choices(base, sample, language)
    first = cz_sources.ordered(sources, cz_sources.QUALITY_SIZE, 0, 0)[0]
    assert first[2] == items[3 if language == 'Czech' else 0][2]
print('Czech priority restricted to the Czech profile passed')

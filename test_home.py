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
props = {}
window = gui.Window.return_value
window.getProperty.side_effect = lambda name: props.get(name,'')
window.setProperty.side_effect = props.__setitem__
window.clearProperty.side_effect = lambda name: props.pop(name,None)
dialog.input.side_effect = ['4321','4321']
dialog.select.return_value = 7
profiles.configure(addon,dialog,None)
family = profiles.profile(addon)
assert family['age']==7 and '4321' not in (family['hash'],family['salt'])
assert profiles.permitted('TV-Y7',7) and not profiles.permitted('TV-Y7',6)
assert profiles.permitted('Rated PG-13',13) and not profiles.permitted('PG-13',12)
for value in ['TV-MA','NC-17','R','',None,'Not Rated','N/A','PG-13 / R','8.6']:
    assert not profiles.permitted(value,17)
dialog.input.side_effect = ['0000','4321','']
assert not profiles.session(family, dialog, '')
nonce=profiles.session(family,dialog,'')
assert nonce and profiles.session(family,dialog,nonce)==nonce
profiles.lock()
assert not profiles.session(family,dialog,nonce)
with patch.object(profiles,'urlopen',return_value=io.BytesIO(json.dumps(
        dict(Response='True', Rated='PG', Type='movie',Title='Example',Year='2022')).encode())) as lookup:
    assert profiles.public_rating('sample','Example.2022.1080p.mkv')==('Example (2022)','PG')
    assert '1080p' not in lookup.call_args.args[0]
print('PIN, session invalidation, age boundaries, unknown ratings and OMDb passed')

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
    panel.onClick(100)
    assert panel.chosen=={'movieid':1}
    controls[100].getSelectedPosition.return_value=1
    panel.onClick(100)
    assert panel.chosen==dict(play='A',file='3',approved_name='Clip.1080p.mkv')
print('Shelves, source matching, Kids isolation, navigation and playback selection passed')

def run(query):
    sys.argv=['plugin://plugin.video.rdsearch/', '1',query]
    return runpy.run_path('plugin.video.rdsearch/main.py')

dialog.input.side_effect = ['0000','0000','0000']
with patch.object(library,'api',side_effect=AssertionError), patch.object(home,'open_home') as opened:
    with patch.object(home,'pick_profile',return_value=None):
        run('')
    assert plugin.addDirectoryItem.call_count == 0
    for query in ['?play=A&file=3','?home=kids&source=downloads','?source=torrents']:
        assert not run(query)['success']
    opened.assert_not_called()
    run('?home=kids')
    assert opened.call_args.args[-1]['age']==7
    resolver = opened.call_args.args[-2]
with patch.object(library,'api',return_value=[dict(id='D',filename='Other.mkv',download='https://example.org/')]):
    try:
        resolver(dict(play='D',source='downloads',approved_name='Safe.mkv'))
        raise AssertionError
    except RuntimeError:
        pass
print('Protected direct routes, Kids routing and changed-file rejection passed')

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

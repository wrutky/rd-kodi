"""Numerical sorting, grouping, and correct links for episodes. Run with python3 -B."""
import sys
import runpy
from urllib.parse import parse_qs, urlsplit
from unittest.mock import MagicMock, patch

sys.path.insert(0, 'plugin.video.rdsearch')
gui, plugin, addon = MagicMock(), MagicMock(), MagicMock()
gui.WindowXMLDialog = object
sys.modules.update(xbmc=MagicMock(), xbmcgui=gui, xbmcaddon=addon, xbmcplugin=plugin)
addon.Addon.return_value.getSetting.side_effect = lambda name: 'test' if name == 'token' else ''
from episodes import numbers, order
from artwork import identify
import home
import catalog
import library

for name, expected in {
    'Show.S2E10.1080p.mkv': (2, (10,)),
    'Show.1x02.mkv': (1, (2,)),
    'Show_S01E02E03.mkv': (1, (2,3)),
    'Show.S01E02-04.mkv': (1, (2,3,4)),
    'Show.S01E02-S01E03.mkv': (1, (2,3)),
    'Show.S01E02 - 12 Days.mkv': (1, (2,)),
    'Show.S00E01.mkv': (0, (1,)),
    'Show/Season 3/Episode 2.mp4': (3, (2,)),
    'Show/Season 3/10 - Finale.mp4': (3, (10,)),
    'Show.Season.2.Episode.3.mkv': (2, (3,)),
    'Show/Specials/01.mkv': (0, (1,)),
    'Show/Season 3/Show.S2E8.mp4': (2, (8,)),
    'Show.2020.1920x1080.mkv': (None,()),
}.items():
    assert numbers(name)==expected, (name,numbers(name))
assert numbers('E03.mkv', 'River.S02.1080p') == (2,(3,))
assert identify('Lake.S02E01E02.mkv') == ('series','Lake','')
assert identify('Lake.Complete.Series.1080p') == ('series','Lake','')
assert sorted(['extra10.mkv','extra2.mkv'],key=order)==['extra2.mkv','extra10.mkv']
print('Filenames, ranges, path context and specials passed')

dialog=gui.Dialog.return_value
home.TVDialog=MagicMock(return_value=dialog)
panel=home.Home()
show=catalog.card('series','Lake')
show['sources']=[
    ('tvshowid',8,'Kodi library'),
    ('downloads','D','Download · Lake.S2E2','Lake.S2E2.mkv'),
    ('torrents','P','Pack','Lake.S02'),
    ('torrents','S','Single','Lake.S10E1.mkv'),
]
local={'episodes':[dict(season=s,episode=e,episodeid=i,title=t)
                  for s,e,i,t in [(2,10,210,'Ten'),(2,2,202,'Two'),(1,1,101,'Pilot'),(0,1,1,'Extras')]]}
pack = [(dict(path='E10.mkv',id=110),'link10'),(dict(path='E3.mkv',id=103),'link3'),
        (dict(path='E02.srt',id=999),'subtitle')]
panel.get_files=MagicMock(side_effect=lambda ident: pack if ident=='P' else [(dict(path='Lake.S10E1.mkv',id=66),'link66')])
with patch.object(home,'rpc',return_value=local):
    dialog.select.side_effect=[2,0,1]
    assert panel.choose(show)==dict(source='downloads',play='D')
    calls=dialog.select.call_args_list
    assert calls[0].args[1]==['Specials','Season 1','Season 2','Season 10']
    assert calls[1].args[1]==['S02E02  Two','S02E03','S02E10  Ten']
    assert len(calls[2].args[1])==2
    panel.get_files.assert_called_once_with('P')
    dialog.select.side_effect=[2,1]
    assert panel.choose(show)==dict(play='P',file='103')
    dialog.select.side_effect=[2,2,0]
    assert panel.choose(show)==dict(episodeid=210)
    dialog.select.side_effect=[2,-1,3,0]
    assert panel.choose(show)==dict(play='S',file='66')
    dialog.select.side_effect=[-1]
    assert panel.choose(show) is None
print('Mixed Kodi and RD series, navigation, duplicate versions and source IDs passed')

family={'age':7,'files':[dict(name='E%d.mkv'%n,path='/Lake/Season 2/E%d.mkv'%n,
        selection=dict(play='P',file=str(n)),age=age) for n,age in [(10,6),(3,13),(2,7)]]}
kids,_=catalog.kids_library([],family,'test')
assert len(kids)==1 and kids[0]['name']=='Lake'
dialog.select.side_effect=[0,0]
panel.get_files.reset_mock()
assert panel.choose(kids[0])==dict(play='P',file='2',approved_name='E2.mkv')
panel.get_files.assert_not_called()
assert dialog.select.call_args.args[1]==['S02E02','S02E10']
print('Kids groups only approved episodes and does not expand the parent pack')

def browse(query):
    plugin.reset_mock()
    sys.argv=['plugin://plugin.video.rdsearch/', '1', query]
    assert runpy.run_path('plugin.video.rdsearch/main.py')['success']
    return [parse_qs(urlsplit(c.args[1]).query) for c in plugin.addDirectoryItem.call_args_list]

info=dict(filename='Lake.Complete.Series', files=[
    dict(path='/Season %d/E%d.mkv'%(s,e), id=i, selected=1,bytes=1000)
    for s,e,i in [(10,1,66),(2,10,110),(2,3,103),(1,1,11)]],links=['link66','link10','link3','link11'])
with patch.object(library,'api',return_value=info):
    assert [r['season'][0] for r in browse('?torrent=P')]==['1','2','10']
    assert [r['file'][0] for r in browse('?torrent=P&season=2')]==['103','110']
with patch.object(library,'api',side_effect=[info,{'download':'https://example.org/3'}]) as api:
    browse('?play=P&file=103')
    assert api.call_args.args[2]=={'link':'link3'}
dialog.input.side_effect=['','0','0']
dialog.select.side_effect=[0]
with patch.object(library,'api',return_value=[dict(id=str(n),filename='Lake.S1E%d.mkv'%n)
                                             for n in (10,2,1)]):
    assert [r['play'][0] for r in browse('?source=downloads')]==['1','2','10']
print('Search order, season folders and playback link mapping passed')

import json

import xbmc
import xbmcgui


def call(method, **params):
    request = dict(jsonrpc='2.0', id=1, method=method, params=params)
    response = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    if 'error' in response:
        raise RuntimeError('Kodi could not apply this control. Check that the video is still playing.')
    return response['result']


def language_name(value):
    code = (value or '').strip()
    if code.lower() in ('', 'und', 'unk', 'unknown'):
        return 'Unknown'
    try:
        name = xbmc.convertLanguage(code, xbmc.ENGLISH_NAME)
        if isinstance(name, str) and name:
            return name
    except (AttributeError, TypeError, RuntimeError):
        pass
    return code


def library_audio(row):
    tracks = (row.get('streamdetails') or {}).get('audio') or []
    names = dict.fromkeys(language_name(track.get('language')) for track in tracks)
    return ', '.join(names)


def track_label(track):
    details = [language_name(track.get('language')), track.get('name'), track.get('codec')]
    if track.get('channels'):
        details.append('{} channels'.format(track['channels']))
    return '{}. {}'.format(track['index'] + 1, ' · '.join(filter(None, details)) or 'Unnamed')


def controls():
    dialog = xbmcgui.Dialog()
    player = next((p['playerid'] for p in call('Player.GetActivePlayers')
                   if p['type'] == 'video'), None)
    if player is None:
        dialog.ok('Playback controls', 'Start a video first, then open playback controls.')
        return
    while True:
        state = call('Player.GetProperties', playerid=player, properties=[
            'subtitles', 'currentsubtitle', 'subtitleenabled', 'audiostreams', 'currentaudiostream'])
        muted = call('Application.GetProperties', properties=['muted'])['muted']
        choice = dialog.select('Playback controls', [
            'Subtitles · ' + ('On' if state['subtitleenabled'] else 'Off'),
            'Audio track', 'Unmute Kodi' if muted else 'Mute Kodi', 'Return to video'])
        if choice < 0:
            return
        if choice == 3:
            xbmc.executebuiltin('ActivateWindow(fullscreenvideo)')
            return
        if choice == 2:
            call('Application.SetMute', mute=not muted)
            continue
        subs = choice == 0
        tracks = state['subtitles' if subs else 'audiostreams']
        if not tracks:
            dialog.ok('Playback controls', 'No subtitle tracks available.' if subs else 'No audio tracks available.')
            continue
        current = state.get('currentsubtitle' if subs else 'currentaudiostream') or {}
        labels = ['Off'] if subs else []
        selected = 0 if subs and not state['subtitleenabled'] else -1
        for track in tracks:
            if track['index'] == current.get('index') and selected < 0:
                selected = len(labels)
            labels.append(track_label(track))
        index = dialog.select('Subtitles' if subs else 'Audio track', labels, preselect=selected)
        if index < 0:
            continue
        if subs:
            if index == 0:
                call('Player.SetSubtitle', playerid=player, subtitle='off')
            else:
                call('Player.SetSubtitle', playerid=player, subtitle=tracks[index-1]['index'], enable=True)
        else:
            call('Player.SetAudioStream', playerid=player, stream=tracks[index]['index'])

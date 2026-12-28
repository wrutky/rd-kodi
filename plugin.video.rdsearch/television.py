"""Remote-driven screens for settings, title details, seasons and episodes."""
import os
import xbmcgui


class ChoiceWindow(xbmcgui.WindowXMLDialog):
    selected = -1

    def onInit(self):
        self.setProperty('RD.Caption', self.caption)
        self.setProperty('RD.Meta', self.meta)
        self.setProperty('RD.Poster', self.poster)
        self.setProperty('RD.Description', self.description)
        listing = self.getControl(710)
        listing.reset()
        listing.addItems([xbmcgui.ListItem(label=value) for value in self.options])
        if self.description:
            listing.setPosition(80, 877)
            listing.setHeight(80)
        listing.selectItem(0)
        self.setFocusId(710)

    def onClick(self, control_id):
        if control_id == 710:
            self.selected = self.getControl(710).getSelectedPosition()
            self.close()

    def onAction(self, action):
        if action.getId() in (10, 92, 110):
            self.close()


class TVDialog:
    def __init__(self, poster=''):
        self.poster = poster

    def select(self, caption, options, meta='', description=''):
        if not options:
            return -1
        window = ChoiceWindow('RDChoice.xml', os.path.dirname(os.path.abspath(__file__)), 'Default', '1080i')
        window.caption = caption
        window.options = options
        window.poster = self.poster
        window.meta = meta
        window.description = description
        window.doModal()
        index = window.selected
        del window
        return index

    def notification(self, caption, message):
        xbmcgui.Dialog().notification(caption, message)

    def ok(self, caption, message):
        self.select(caption, ['Back'], description=message)

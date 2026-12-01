import maya.cmds as mc
from PySide6.QtWidgets import QMainWindow, QWidget
from PySide6.QtCore import Qt

import maya.OpenMayaUI as omui
from shiboken6 import wrapInstance

def GetMayaMainWindow()->QMainWindow:
    mayaMainWindow = omui.MQtUtil.mainWindow()

    # mayaMainWindow is a low C++ object, we convert it to an int to get it's address, and then convert to python QMainWindow
    return wrapInstance(int(mayaMainWindow), QMainWindow)

def RemoveWidgetWithHash(hashName):
    for widget in GetMayaMainWindow().findChildren(QWidget, hashName):
        # close the window
        widget.deleteLater()

class QMayaWidget(QWidget):
    def __init__(self):
        super().__init__(parent = GetMayaMainWindow())
        # remove any existing widget that has the hash name
        RemoveWidgetWithHash(self.GetWidgetHash())
        # give every new instance of this widget the same widget hash as their name
        self.setObjectName(self.GetWidgetHash())
        self.setWindowFlags(Qt.WindowType.Window)

    # a hash is a globally unique id
    def GetWidgetHash(self):
        return "2b739a6972fb948f0fc978fa411c7cdd"


import importlib
import mayaRiggingTools.core.mayaUtilities
importlib.reload(mayaRiggingTools.core.mayaUtilities)

from mayaRiggingTools.core.mayaWidget import QMayaWidget
from mayaRiggingTools.core.mayaUtilities import (CreateFKCircleControllerWithDriverForJnt,
                                                 CreatePlus,
                                                 GetPosAsMVec,
                                                 SetPosToMVec,
                                                 LockAndHideTransforms
                                                 )
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QMessageBox,
                               QDoubleSpinBox, QComboBox, QCheckBox)
from PySide6.QtGui import QRegularExpressionValidator
import maya.cmds as mc
from maya.OpenMaya import MVector


# words we look for in the joint names to figure out which finger is which
FINGER_KEYWORDS = {
    "thumb": ["thumb"],
    "index": ["index", "pointer"],
    "middle": ["middle"],
    "ring": ["ring"],
    "pinky": ["pinky", "pinkie", "little"],
}
NON_THUMB_ORDER = ["index", "middle", "ring", "pinky"]

# each pose gets its own 0-1 attribute on the hand controller (named in lowerCamelCase, e.g. thumbsUp)
# poses add together, so they can be blended
POSE_NAMES = ["Fist", "Point", "Victory", "ThumbsUp", "Rock", "Relaxed"]

# bend angles (degrees) for joint 0, 1, 2 of each finger, joints past the list use the last value
# "default" is used for any finger not listed in the pose
STRAIGHT = [0, 0, 0]
CURLED = [80, 100, 70]
THUMB_CURLED = [20, 40, 50]
POSE_BENDS = {
    "Fist":     {"thumb": THUMB_CURLED, "default": CURLED},
    "Point":    {"thumb": THUMB_CURLED, "index": STRAIGHT, "default": CURLED},
    "Victory":  {"thumb": THUMB_CURLED, "index": STRAIGHT, "middle": STRAIGHT, "default": CURLED},
    "ThumbsUp": {"thumb": STRAIGHT, "default": CURLED},
    "Rock":     {"thumb": THUMB_CURLED, "index": STRAIGHT, "pinky": STRAIGHT, "default": CURLED},
    "Relaxed":  {"thumb": [5, 10, 10], "default": [10, 20, 15]},
}
# spread angles (degrees) on the first joint of each finger, anything not listed is 0
POSE_SPREADS = {
    "Victory": {"index": -12, "middle": 12},
    "Rock": {"index": -10, "pinky": 10},
}


def PoseAttrName(poseName):
    return poseName[0].lower() + poseName[1:]


class HandRiggerException(Exception):
    pass


class Finger:
    def __init__(self, key, jnts):
        # key is thumb/index/middle/ring/pinky, or finger01, finger02... if we can't tell
        self.key = key
        # the joints that get a controller (the tip joint at the end of the chain is skipped)
        self.jnts = jnts
        # how much this finger moves with the hand "spread" attribute, -1 to 1
        self.spreadFactor = 0.0


class HandRigger:
    def __init__(self):
        self.nameBase = None
        self.wristJnt = None
        self.fingers = []
        self.controllerSize = 2
        # the rotate axes that bend and spread the fingers, they depend on how the joints are oriented
        self.bendAxis = "Z"
        self.invertBend = False
        self.spreadAxis = "Y"
        self.invertSpread = False

    def CollectWristJnt(self):
        selection = mc.ls(sl=True, l=True)
        if not selection or len(selection) != 1 or mc.objectType(selection[0]) != "joint":
            raise HandRiggerException("please select only the wrist joint")

        wrist = selection[0]
        fingerRoots = mc.listRelatives(wrist, c=True, type="joint", f=True)
        if not fingerRoots:
            raise HandRiggerException(f"{wrist} has no child joints, please select the wrist joint")

        self.wristJnt = wrist
        self.fingers = self.BuildFingers(fingerRoots)

    def GetChain(self, rootJnt):
        # walk down the first child joint until we hit the tip
        chain = [rootJnt]
        while True:
            children = mc.listRelatives(chain[-1], c=True, type="joint", f=True)
            if not children:
                break
            chain.append(children[0])
        # the tip joint has nothing to rotate, so it doesn't need a controller
        return chain[:-1] if len(chain) > 1 else chain

    def GuessFingerKey(self, jnt):
        name = jnt.split("|")[-1].lower()
        for key, words in FINGER_KEYWORDS.items():
            for word in words:
                if word in name:
                    return key
        return None

    def BuildFingers(self, fingerRoots):
        keys = [self.GuessFingerKey(root) for root in fingerRoots]

        # if the names don't tell us (or two fingers got the same name), fall back to the outliner order
        if None in keys or len(set(keys)) != len(keys):
            if len(fingerRoots) == 5:
                keys = ["thumb"] + NON_THUMB_ORDER
            elif len(fingerRoots) == 4:
                keys = list(NON_THUMB_ORDER)
            else:
                keys = [f"finger{i + 1:02d}" for i in range(len(fingerRoots))]

        fingers = [Finger(key, self.GetChain(root)) for key, root in zip(keys, fingerRoots)]

        # spread the non-thumb fingers from -1 (index side) to 1 (pinky side), the thumb goes with the index
        nonThumbs = [f for f in fingers if f.key != "thumb"]
        nonThumbs.sort(key=lambda f: NON_THUMB_ORDER.index(f.key) if f.key in NON_THUMB_ORDER else 0)
        for i, finger in enumerate(nonThumbs):
            finger.spreadFactor = -1 + 2 * i / (len(nonThumbs) - 1) if len(nonThumbs) > 1 else 0
        for finger in fingers:
            if finger.key == "thumb":
                finger.spreadFactor = -1

        return fingers

    def RigHand(self):
        if not self.wristJnt:
            raise HandRiggerException("please select the wrist joint first")
        if not self.nameBase:
            raise HandRiggerException("please enter a name base")

        if self.bendAxis == self.spreadAxis:
            raise HandRiggerException("the bend axis and spread axis can't be the same")

        bendAttr = "rotate" + self.bendAxis
        spreadAttr = "rotate" + self.spreadAxis
        bendSign = -1 if self.invertBend else 1
        spreadSign = -1 if self.invertSpread else 1

        # everything in the hand rig follows the wrist
        followGrp = mc.group(em=True, n=f"{self.nameBase}_follow_grp")
        mc.matchTransform(followGrp, self.wristJnt)

        # global hand controller that only holds the attributes, placed above the wrist
        handCtrl = CreatePlus(f"ac_{self.nameBase}", self.controllerSize * 0.5)
        handCtrlGrp = mc.group(handCtrl, n=f"{handCtrl}_grp")
        handCtrlGrp = mc.parent(handCtrlGrp, followGrp)[0]
        SetPosToMVec(handCtrlGrp, GetPosAsMVec(self.wristJnt) + MVector(0, self.controllerSize * 4, 0))
        # keep the plus upright in world space instead of inheriting the wrist rotation
        mc.xform(handCtrlGrp, ro=(0, 0, 0), ws=True)
        LockAndHideTransforms(handCtrl)

        mc.addAttr(handCtrl, ln="curl", k=True, at="double", min=-90, max=90)
        mc.addAttr(handCtrl, ln="spread", k=True, at="double", min=-30, max=30)
        for finger in self.fingers:
            mc.addAttr(handCtrl, ln=f"{finger.key}Bend", k=True, at="double", min=-90, max=90)
        for poseName in POSE_NAMES:
            mc.addAttr(handCtrl, ln=PoseAttrName(poseName), k=True, at="double", min=0, max=1)

        for finger in self.fingers:
            parentCtrl = None
            for jntIndex, jnt in enumerate(finger.jnts):
                ctrl, drv, grp = CreateFKCircleControllerWithDriverForJnt(jnt, self.controllerSize)
                grp = mc.parent(grp, parentCtrl if parentCtrl else followGrp)[0]
                parentCtrl = ctrl

                # the thumb only follows half of the hand curl
                curlScale = 0.5 if finger.key == "thumb" else 1.0
                bendTerms = [f"{handCtrl}.{finger.key}Bend", f"{curlScale} * {handCtrl}.curl"]
                # add "poseAttr * angle" for every pose that bends this joint
                for poseName in POSE_NAMES:
                    bends = POSE_BENDS[poseName].get(finger.key, POSE_BENDS[poseName].get("default", STRAIGHT))
                    angle = bends[min(jntIndex, len(bends) - 1)]
                    if angle:
                        bendTerms.append(f"{handCtrl}.{PoseAttrName(poseName)} * {angle}")
                expr = f"{drv}.{bendAttr} = {bendSign} * ({' + '.join(bendTerms)});\n"

                # only the first joint of each finger spreads
                if jntIndex == 0:
                    spreadTerms = [f"{finger.spreadFactor} * {handCtrl}.spread"]
                    for poseName in POSE_NAMES:
                        angle = POSE_SPREADS.get(poseName, {}).get(finger.key, 0)
                        if angle:
                            spreadTerms.append(f"{handCtrl}.{PoseAttrName(poseName)} * {angle}")
                    expr += f"{drv}.{spreadAttr} = {spreadSign} * ({' + '.join(spreadTerms)});\n"

                mc.expression(s=expr, n=f"{drv}_expr")

        mc.parentConstraint(self.wristJnt, followGrp, mo=True)
        mc.group(followGrp, n=f"{self.nameBase}_rig_grp")


class HandRiggerWidget(QMayaWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Hand Rigger")

        self.rigger = HandRigger()

        masterLayout = QVBoxLayout()
        self.setLayout(masterLayout)

        masterLayout.addWidget(QLabel("Please select the wrist joint:"))

        wristLayout = QHBoxLayout()
        masterLayout.addLayout(wristLayout)
        wristLayout.addWidget(QLabel("Wrist:"))
        self.wristLineEdit = QLineEdit()
        self.wristLineEdit.setReadOnly(True)
        wristLayout.addWidget(self.wristLineEdit)
        collectWristBtn = QPushButton("<<<")
        collectWristBtn.clicked.connect(self.CollectWristBtnClicked)
        wristLayout.addWidget(collectWristBtn)

        # shows which fingers were found so the user can check before rigging
        self.fingersLabel = QLabel("Fingers: none")
        self.fingersLabel.setWordWrap(True)
        masterLayout.addWidget(self.fingersLabel)

        nameLayout = QHBoxLayout()
        masterLayout.addLayout(nameLayout)
        nameLayout.addWidget(QLabel("name base:"))
        self.nameBaseLineEdit = QLineEdit()
        self.nameBaseLineEdit.setValidator(QRegularExpressionValidator("[a-zA-Z_]+[0-9]*"))
        nameLayout.addWidget(self.nameBaseLineEdit)

        sizeLayout = QHBoxLayout()
        masterLayout.addLayout(sizeLayout)
        sizeLayout.addWidget(QLabel("controller size:"))
        self.ctrlSizeSpinBox = QDoubleSpinBox()
        self.ctrlSizeSpinBox.setRange(0.1, 1000)
        self.ctrlSizeSpinBox.setValue(self.rigger.controllerSize)
        sizeLayout.addWidget(self.ctrlSizeSpinBox)

        bendLayout = QHBoxLayout()
        masterLayout.addLayout(bendLayout)
        bendLayout.addWidget(QLabel("finger bend axis:"))
        self.bendAxisComboBox = QComboBox()
        self.bendAxisComboBox.addItems(["X", "Y", "Z"])
        self.bendAxisComboBox.setCurrentText(self.rigger.bendAxis)
        bendLayout.addWidget(self.bendAxisComboBox)
        self.invertBendCheckBox = QCheckBox("invert bend")
        bendLayout.addWidget(self.invertBendCheckBox)

        spreadLayout = QHBoxLayout()
        masterLayout.addLayout(spreadLayout)
        spreadLayout.addWidget(QLabel("finger spread axis:"))
        self.spreadAxisComboBox = QComboBox()
        self.spreadAxisComboBox.addItems(["X", "Y", "Z"])
        self.spreadAxisComboBox.setCurrentText(self.rigger.spreadAxis)
        spreadLayout.addWidget(self.spreadAxisComboBox)
        self.invertSpreadCheckBox = QCheckBox("invert spread")
        spreadLayout.addWidget(self.invertSpreadCheckBox)

        rigBtn = QPushButton("Rig Hand")
        rigBtn.clicked.connect(self.RigBtnClicked)
        masterLayout.addWidget(rigBtn)

    def CollectWristBtnClicked(self):
        try:
            self.rigger.CollectWristJnt()
            self.wristLineEdit.setText(self.rigger.wristJnt.split("|")[-1])
            fingerInfo = [f"{finger.key} ({len(finger.jnts)} ctrls)" for finger in self.rigger.fingers]
            self.fingersLabel.setText("Fingers: " + ", ".join(fingerInfo))
        except HandRiggerException as e:
            QMessageBox.critical(self, "failed to collect wrist", f"{e}")

    def RigBtnClicked(self):
        try:
            self.rigger.nameBase = self.nameBaseLineEdit.text()
            self.rigger.controllerSize = self.ctrlSizeSpinBox.value()
            self.rigger.bendAxis = self.bendAxisComboBox.currentText()
            self.rigger.invertBend = self.invertBendCheckBox.isChecked()
            self.rigger.spreadAxis = self.spreadAxisComboBox.currentText()
            self.rigger.invertSpread = self.invertSpreadCheckBox.isChecked()
            self.rigger.RigHand()
        except HandRiggerException as e:
            QMessageBox.critical(self, "failed to rig the hand", f"{e}")

    def GetWidgetHash(self):
        return "c41f8e2a7b9d4e06a3f5b8d2e7c19a64"


HandRiggerWidget().show()

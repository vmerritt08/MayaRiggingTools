import importlib
import mayaRiggingTools.core.mayaUtilities
importlib.reload(mayaRiggingTools.core.mayaUtilities)


from mayaRiggingTools.core.mayaWidget import QMayaWidget
#Importing CreateFKCircleControllerForJnt to be used in RigLimb
from mayaRiggingTools.core.mayaUtilities import (GetParent, 
                                                 CreateFKCircleControllerForJnt, 
                                                 CreateIKBoxControllerForJnt, 
                                                 CreatePlus,
                                                 GetPosAsMVec,
                                                 PrintVec,
                                                 SetPosToMVec,
                                                 SetControllerThickness,
                                                 SetControllerColor
                                                 )
from PySide6.QtWidgets import (QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QMessageBox, QDoubleSpinBox,
                               QSlider, QComboBox, QColorDialog)
from PySide6.QtGui import QRegularExpressionValidator, QColor, QPixmap, QIcon
from PySide6.QtCore import Qt
import maya.cmds as mc
from maya.OpenMaya import MVector

class LimbRiggerException(Exception):
    pass

class LimbRigger:
    def __init__(self):
        self.nameBase = None
        self.rootJnt = None
        self.midJnt = None
        self.endJnt = None
        # size used for the fk circles, ik box, and pole vector locator
        self.controllerSize = 10
        # curve line width of the controllers
        self.controllerThickness = 1
        # (r, g, b) from 0 to 1, None keeps maya's default color
        self.controllerColor = None

    def CollectSelectionAsJnts(self):
        selection = mc.ls(sl=True)
        if not selection or len(selection) !=3:
            raise LimbRiggerException(f"{selection} is in the wrong selection, please select the root, middle, and end joint of the limb")

        for selected in selection:
            if mc.objectType(selected) != "joint":
                raise LimbRiggerException(f"{selection} is not a joint, please select the root, middle, and end joint of the limb")

        if GetParent(selection[2]) != selection[1] or GetParent(selection[1]) != selection[0]:
            raise LimbRiggerException(f"selected joints are not a limb chain: {selection}")

        self.rootJnt = selection[0]
        self.midJnt = selection[1]
        self.endJnt = selection[2]

    # rigging each ctrl in CreateFKCircleControllerForJnt function
    def RigLimb(self):
        endCtrl, endCtrlGrp = CreateFKCircleControllerForJnt(self.endJnt, self.controllerSize)
        midCtrl, midCtrlGrp = CreateFKCircleControllerForJnt(self.midJnt, self.controllerSize)
        rootCtrl, rootCtrlGrp = CreateFKCircleControllerForJnt(self.rootJnt, self.controllerSize)

        #make the fk work
        mc.parent (endCtrlGrp, midCtrl)
        mc.parent (midCtrlGrp, rootCtrl)

        ikEndCtrl, ikEndCtrlGrp = CreateIKBoxControllerForJnt(self.endJnt, self.controllerSize)



        ikHandleName = f"ikHandle_{self.nameBase}"
        mc.ikHandle(n=ikHandleName, sj=self.rootJnt, ee=self.endJnt, sol="ikRPsolver")

        rootJntPos = GetPosAsMVec(self.rootJnt)
        endJntPos = GetPosAsMVec(self.endJnt)
        poleVectorValues = mc.getAttr(f"{ikHandleName}.poleVector")[0]
        poleVector = MVector(poleVectorValues[0], poleVectorValues[1], poleVectorValues[2])
        #normalize the pole vector distance
        poleVector.normalize()

        print(rootJntPos)
        print(endJntPos)
        print(poleVector)


        rootToEndVec: MVector = endJntPos - rootJntPos
        #length of the arm
        limbLength = rootToEndVec.length()

        #how we can find the proper location for the poleVector
        poleVectorCtrlPos = rootJntPos + rootToEndVec/2.0 + poleVector * limbLength
        # make locator at that position
        ikMidCtrl = f"ac_ik_{self.midJnt}"
        mc.spaceLocator(n=ikMidCtrl)
        # scale the locator shape (not the transform) so it matches the controller size
        mc.setAttr(f"{ikMidCtrl}.localScale", self.controllerSize, self.controllerSize, self.controllerSize, type="double3")
        #make a grp name, and give the locator that name
        ikMidCtrlGrp = f"{ikMidCtrl}_grp"
        mc.group(ikMidCtrl, n=ikMidCtrlGrp)

        #setting the position of the poleVecto GRP so it's not at (0,0,0)
        SetPosToMVec(ikMidCtrlGrp, poleVectorCtrlPos)
        # giving the group a constraint to the poleVector
        mc.poleVectorConstraint(ikMidCtrl, ikHandleName)

        # parenting ik box to end ik ctrl
        mc.parent(ikHandleName, ikEndCtrl)
        
        ikfkBlendCtrl = CreatePlus(self.nameBase + "_ikfk_blend", 1)
        ikfkBlendGrp = f"{ikfkBlendCtrl}_grp"
        mc.group(ikfkBlendCtrl, n=ikfkBlendGrp)
        ikfkBlendPos = rootJntPos + MVector(rootJntPos.x, 0, 0)
        SetPosToMVec(ikfkBlendCtrl, ikfkBlendPos)

        # give ikfk blend a 0-1 slider attribute in the attribute editor
        ikfkBlendAttrName = "ikfk_blend"
        mc.addAttr(ikfkBlendCtrl, ln=ikfkBlendAttrName, k=True, min=0, max=1, at="double")
        ikfkBlendAttr = f"{ikfkBlendCtrl}.{ikfkBlendAttrName}"

        mc.setAttr(f"{ikfkBlendCtrl}.tx", lock=True, channelBox=False, k=False)
        mc.setAttr(f"{ikfkBlendCtrl}.ty", lock=True, channelBox=False, k=False)
        mc.setAttr(f"{ikfkBlendCtrl}.tz", lock=True, channelBox=False, k=False)

        mc.setAttr(f"{ikfkBlendCtrl}.sx", lock=True, channelBox=False, k=False)
        mc.setAttr(f"{ikfkBlendCtrl}.sy", lock=True, channelBox=False, k=False)
        mc.setAttr(f"{ikfkBlendCtrl}.sz", lock=True, channelBox=False, k=False)

        mc.setAttr(f"{ikfkBlendCtrl}.rx", lock=True, channelBox=False, k=False)
        mc.setAttr(f"{ikfkBlendCtrl}.ry", lock=True, channelBox=False, k=False)
        mc.setAttr(f"{ikfkBlendCtrl}.rz", lock=True, channelBox=False, k=False)

        mc.setAttr(f"{ikfkBlendCtrl}.v", lock=True, channelBox=False, k=False)

        endOrientConstraint = mc.orientConstraint(ikEndCtrl, self.endJnt)[0] #creates an orientConstraint

        weights = mc.OrientConstraint
        
        #creating expressions
        mc.expression(s=f"{ikHandleName}.ikBlend={ikfkBlendAttr};")
        mc.expression(s=f"{ikEndCtrlGrp}.v={ikfkBlendAttr};")
        mc.expression(s=f"{ikMidCtrlGrp}.v={ikfkBlendAttr};")

        # finish the rest of the rig
        # 1st, control the fk visibility with expression (like the other expressions, but wuth minus??), you only need one line

        # IK/FK attribute is a float between 0 and 1. 1 is IK and 0 is FK. So we need to subtract 1 from IK to get FK.
        mc.expression(s=f"{rootCtrlGrp}.v=1 - {ikfkBlendAttr};")

        # 2, control the ikfk blend for the wrist rotation with expression, should be 2 lines, each controls one of the weight on the orient constraint
        
        #defining what the weight variable is, storing the names of the returned weights from mc.orientContraint... searching inside of it
        weights = mc.orientConstraint(endOrientConstraint, q=True, weightAliasList=True)

        # sane idk as the fk/ik visibility switch, but switching thre weights of the endOrientConstraint variable. 
        # Defining 1 as IK's control influence on the wrist and 0 as FK's control on the wrist.
        mc.expression(s=f"{endOrientConstraint}.{weights[0]} = 1 - {ikfkBlendAttr};")
        mc.expression(s=f"{endOrientConstraint}.{weights[1]} = {ikfkBlendAttr};")
       
        # 3, group everything into a group with the name self.nameBase+"_rig_grp"

        mc.group(ikEndCtrlGrp, ikMidCtrlGrp, ikHandleName, rootCtrlGrp, ikfkBlendGrp, n=self.nameBase + "_rig_grp")

        # apply the thickness and color to every controller the animator will use
        for ctrl in [rootCtrl, midCtrl, endCtrl, ikEndCtrl, ikMidCtrl, ikfkBlendCtrl]:
            SetControllerThickness(ctrl, self.controllerThickness)
            SetControllerColor(ctrl, self.controllerColor)


        #supposed to be 3-5 lines of code????
        
        print("rigging")

class LimbRiggerWidget(QMayaWidget):
    # (name, (r, g, b)) preset colors for the color dropdown
    presetColors = [
        ("Red", (1.0, 0.0, 0.0)),
        ("Blue", (0.0, 0.25, 1.0)),
        ("Yellow", (1.0, 1.0, 0.0)),
        ("Green", (0.0, 1.0, 0.0)),
        ("Cyan", (0.0, 1.0, 1.0)),
        ("Magenta", (1.0, 0.0, 1.0)),
        ("Orange", (1.0, 0.5, 0.0)),
        ("White", (1.0, 1.0, 1.0)),
    ]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Limb Rigger")

        self.rigger = LimbRigger()

        masterLayout = QVBoxLayout()
        self.setLayout(masterLayout)

        masterLayout.addWidget(QLabel("Please Select the root, middle, and end joint of the limb:"))

        jntInfoLayout = QHBoxLayout()
        masterLayout.addLayout(jntInfoLayout)
        jntInfoLayout.addWidget(QLabel("Joints:"))
        self.jntSelectionLineEdit = QLineEdit()
        self.jntSelectionLineEdit.setReadOnly(True)
        jntInfoLayout.addWidget(self.jntSelectionLineEdit)
        collectJntNameBtn = QPushButton("<<<")
        collectJntNameBtn.clicked.connect(self.CollectJntNameBtnClicked)
        jntInfoLayout.addWidget(collectJntNameBtn)

        rigInfoLayout = QHBoxLayout()
        masterLayout.addLayout(rigInfoLayout)
        rigInfoLayout.addWidget(QLabel("name base:"))
        self.nameBaseLineEdit = QLineEdit()
        self.nameBaseLineEdit.setValidator(QRegularExpressionValidator("[a-zA-Z_]+[0-9]*"))



        rigInfoLayout.addWidget(self.nameBaseLineEdit)

        ctrlSizeLayout = QHBoxLayout()
        masterLayout.addLayout(ctrlSizeLayout)
        ctrlSizeLayout.addWidget(QLabel("controller size:"))
        self.ctrlSizeSpinBox = QDoubleSpinBox()
        self.ctrlSizeSpinBox.setRange(0.1, 1000)
        self.ctrlSizeSpinBox.setValue(self.rigger.controllerSize)
        ctrlSizeLayout.addWidget(self.ctrlSizeSpinBox)

        # thickness: a slider plus a label that shows the current value
        thicknessLayout = QHBoxLayout()
        masterLayout.addLayout(thicknessLayout)
        thicknessLayout.addWidget(QLabel("controller thickness:"))
        self.thicknessSlider = QSlider(Qt.Orientation.Horizontal)
        self.thicknessSlider.setRange(1, 10)
        self.thicknessSlider.setValue(self.rigger.controllerThickness)
        thicknessLayout.addWidget(self.thicknessSlider)
        self.thicknessValueLabel = QLabel(str(self.thicknessSlider.value()))
        self.thicknessValueLabel.setMinimumWidth(20)
        thicknessLayout.addWidget(self.thicknessValueLabel)
        self.thicknessSlider.valueChanged.connect(lambda value: self.thicknessValueLabel.setText(str(value)))

        # color: a dropdown of preset colors, the last item opens a color picker for a custom color
        colorLayout = QHBoxLayout()
        masterLayout.addLayout(colorLayout)
        colorLayout.addWidget(QLabel("controller color:"))
        self.colorComboBox = QComboBox()
        self.colorComboBox.addItem("Default", None)
        for colorName, rgb in self.presetColors:
            self.colorComboBox.addItem(self.MakeColorIcon(rgb), colorName, rgb)
        self.colorComboBox.addItem("Custom...", None)
        self.customColorIndex = self.colorComboBox.count() - 1
        self.lastColorIndex = 0
        self.colorComboBox.activated.connect(self.ColorComboBoxActivated)
        colorLayout.addWidget(self.colorComboBox)

        rigBtn = QPushButton("Rig Limb")
        rigBtn.clicked.connect(self.RigBtnClicked)
        masterLayout.addWidget(rigBtn)

    def RigBtnClicked(self):
        try:

            #name base has to be properly updated
            # how to get the text wirtten in a QLineEdit
            # self.rigger 
            #nameBase is an attribute of that instance, just like car has the attributes of gas, mileage, and wheels.
            # assigning the nameBase attribute to the text of the variable (nameBaseLineEdit)
            self.rigger.nameBase = self.nameBaseLineEdit.text()
            self.rigger.controllerSize = self.ctrlSizeSpinBox.value()
            self.rigger.controllerThickness = self.thicknessSlider.value()
            self.rigger.controllerColor = self.colorComboBox.currentData()
            self.rigger.RigLimb()
        except LimbRiggerException as e:
            QMessageBox.critical(self, "failed rig the limb", f"{e}")

    def CollectJntNameBtnClicked(self):
        try:
            self.rigger.CollectSelectionAsJnts()
            self.jntSelectionLineEdit.setText(f"{self.rigger.rootJnt},{self.rigger.midJnt},{self.rigger.endJnt}")
        except LimbRiggerException as e:
            QMessageBox.critical(self, "failed to collect Joints", f"{e}")


    def MakeColorIcon(self, rgb):
        # small square swatch so the dropdown shows what each color looks like
        pixmap = QPixmap(16, 16)
        pixmap.fill(QColor.fromRgbF(rgb[0], rgb[1], rgb[2]))
        return QIcon(pixmap)

    def ColorComboBoxActivated(self, index):
        if index != self.customColorIndex:
            self.lastColorIndex = index
            return

        # start the picker from the current custom color if there is one
        currentCustom = self.colorComboBox.itemData(self.customColorIndex)
        initialColor = QColor.fromRgbF(*currentCustom) if currentCustom else QColor(Qt.GlobalColor.white)
        pickedColor = QColorDialog.getColor(initialColor, self, "Pick Controller Color")

        if not pickedColor.isValid():
            # user cancelled, go back to whatever was selected before
            self.colorComboBox.setCurrentIndex(self.lastColorIndex)
            return

        rgb = (pickedColor.redF(), pickedColor.greenF(), pickedColor.blueF())
        self.colorComboBox.setItemData(self.customColorIndex, rgb)
        self.colorComboBox.setItemIcon(self.customColorIndex, self.MakeColorIcon(rgb))
        self.lastColorIndex = self.customColorIndex

    def GetWidgetHash(self):
        return "gndjfhgirtu695u4ehjrtgh30495ujtlsmfvg"

LimbRiggerWidget().show()

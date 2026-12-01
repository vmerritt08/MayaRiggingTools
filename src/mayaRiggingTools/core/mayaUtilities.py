import maya.cmds as mc
#to run maya commands through python
import maya.mel as mel
from maya.OpenMaya import MVector

def GetParent(objectToGetParent):
    parent = mc.listRelatives(objectToGetParent, p=True)
    if not parent or len(parent) == 0:
        return None

    return parent [0]

def CreateFKCircleControllerForJnt(jnt, size=10):
    ctrlName = "ac_fk_" + jnt
    mc.circle(n=ctrlName, r=size, nr=(1,0,0))
    ctrlGrp = ctrlName + "_grp"
    mc.group(n=ctrlGrp)
    mc.matchTransform(ctrlGrp, jnt)
    mc.orientConstraint(ctrlName, jnt)

    return ctrlName, ctrlGrp

def CreateIKBoxControllerForJnt(jnt, size=10):
    boxName = "ac_ik_" + jnt
    boxName = CreateBox(boxName, size)
    boxGrpName = boxName + "_grp"
    mc.group(boxName, n=boxGrpName)
    mc.matchTransform(boxGrpName, jnt)

    return boxName, boxGrpName


#creating box ctrl for IK
def CreateBox(name, size):
    #used with the f so it can be formated with the name that we do have in the function call
    mel.eval(f"curve -n {name} -d 1 -p -0.5 -0.5 0.5 -p -0.5 0.5 0.5 -p 0.5 0.5 0.5 -p 0.5 -0.5 0.5 -p -0.5 -0.5 0.5 -p -0.5 -0.5 -0.5 -p -0.5 0.5 -0.5 -p -0.5 0.5 0.5 -p -0.5 0.5 -0.5 -p 0.5 0.5 -0.5 -p 0.5 -0.5 -0.5 -p -0.5 -0.5 -0.5 -p 0.5 -0.5 -0.5 -p 0.5 -0.5 0.5 -p 0.5 0.5 0.5 -p 0.5 0.5 -0.5 -k 0 -k 1 -k 2 -k 3 -k 4 -k 5 -k 6 -k 7 -k 8 -k 9 -k 10 -k 11 -k 12 -k 13 -k 14 -k 15;")
    #now we are scaling the controller and freezes its transforms. Scale is three times for x,y,z. Double3 is the type as the scale in maya is a double, and will make all of the sizes three times bigger
    mc.setAttr(f"{name}.scale", size, size, size, type="double3")

    mc.makeIdentity(name, apply=True)
    return name
    
    #mc.setAttr(f"{name}.sx", size)
    #mc.setAttr(f"{name}.sy", size)
    #mc.setAttr(f"{name}.sz", size)
def CreatePlus(name, size):
    mel.eval(f"curve -n {name} -d 1 -p -1 1 0 -p -1 3 0 -p 1 3 0 -p 1 1 0 -p 3 1 0 -p 3 -1 0 -p 1 -1 0 -p 1 -3 0 -p -1 -3 0 -p -1 -1 0 -p -3 -1 0 -p -3 1 0 -p -1 1 0 -k 0 -k 1 -k 2 -k 3 -k 4 -k 5 -k 6 -k 7 -k 8 -k 9 -k 10 -k 11 -k 12;")
    mc.setAttr(f"{name}.scale", size, size, size, type="double3")  
    #This is freeze transformation, as we are applying the change we made to the shape
    mc.makeIdentity(name, apply=True)
    return name 


def GetPosAsMVec(Object)->MVector:
    # q means we are querying, t means we query translate, ws means world space
    # positions is going to be a list of numbers (x, y, z)
    positions = mc.xform(Object, q=True, t=True, ws=True) # returns [x, y, z] where x, y, z, is the x,y,z translation
    # returning as a vector
    return MVector(positions[0], positions[1], positions[2])

#so we can see that values we are printing, allowing for debugging
def PrintVec(vec: int):
    print(f"<{vec.x},{vec.y},{vec.z}>")

def SetPosToMVec(Object, vec):
    mc.xform(Object, t=(vec.x, vec.y, vec.z), ws=True)


def GetShapes(ctrl):
    # the visible curve/locator lives on the shape node under the transform
    return mc.listRelatives(ctrl, s=True, f=True) or []

def SetControllerThickness(ctrl, thickness):
    # lineWidth exists on nurbsCurve shapes (Maya 2018+), locators don't have it so we skip them
    for shape in GetShapes(ctrl):
        if mc.attributeQuery("lineWidth", node=shape, exists=True):
            mc.setAttr(f"{shape}.lineWidth", thickness)

def SetControllerColor(ctrl, color):
    # color is (r, g, b) with each value from 0 to 1, None means keep maya's default color
    if color is None:
        return

    for shape in GetShapes(ctrl):
        mc.setAttr(f"{shape}.overrideEnabled", 1)
        # 1 means use the RGB color instead of the color index
        mc.setAttr(f"{shape}.overrideRGBColors", 1)
        mc.setAttr(f"{shape}.overrideColorRGB", color[0], color[1], color[2], type="double3")

def CreateFKCircleControllerWithDriverForJnt(jnt, size=10):
    # same as CreateFKCircleControllerForJnt, but with an extra "driver" group between the group and the ctrl:
    #   ac_fk_<jnt>_grp > ac_fk_<jnt>_drv > ac_fk_<jnt>
    # global controls (expressions) rotate the _drv group, so the animator can still key the ctrl on top of it
    shortName = jnt.split("|")[-1]
    ctrlName = mc.circle(n="ac_fk_" + shortName, r=size, nr=(1,0,0), ch=False)[0]
    ctrlGrp = mc.group(em=True, n=ctrlName + "_grp")
    ctrlDrv = mc.group(em=True, n=ctrlName + "_drv", p=ctrlGrp)
    ctrlName = mc.parent(ctrlName, ctrlDrv)[0]
    # move the whole stack to the joint, the drv and ctrl stay zeroed out under the grp
    mc.matchTransform(ctrlGrp, jnt)
    mc.orientConstraint(ctrlName, jnt)

    return ctrlName, ctrlDrv, ctrlGrp

def LockAndHideTransforms(obj):
    # used for controllers that only hold custom attributes
    for attr in ["tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v"]:
        mc.setAttr(f"{obj}.{attr}", lock=True, channelBox=False, k=False)

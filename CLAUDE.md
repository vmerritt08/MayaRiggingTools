# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Python rigging tools that run **inside Autodesk Maya** (Python 3.12, PySide6). There is no build system, test suite, or linter; code can only be executed in a live Maya session because it depends on `maya.cmds`, `maya.OpenMaya`, and Maya's Qt main window.

## Running / installing

- Install: drag `install.mel` into the Maya viewport. It adds a shelf button to the currently selected shelf for each tool registered via `AddPluginToShelf("<scriptName>", "<label>")` at the bottom of the file.
- The shelf button appends `<repo>/src/` to `sys.path` and then `exec(open(".../src/mayaRiggingTools/tools/<scriptName>.py").read())`. Tool files are therefore **run as scripts, not imported**: each ends with a module-level call that shows its UI (e.g. `LimbRiggerWidget().show()`).
- Shelf icons are looked up as `assets/icons/<scriptName>.png`, falling back to `pythonFamily.png`.
- To add a new tool: create `src/mayaRiggingTools/tools/<name>.py` ending with a call that opens its widget, add an optional `assets/icons/<name>.png`, and add an `AddPluginToShelf` line to `install.mel`.

## Architecture

- `src/mayaRiggingTools/core/mayaWidget.py` — `QMayaWidget`, the base class for all tool windows. It parents itself to Maya's main window (via `omui.MQtUtil.mainWindow()` + `shiboken6.wrapInstance`) and uses `GetWidgetHash()` as its Qt object name; on construction it deletes any existing widget with the same name, so reopening a tool replaces the old window. **Every subclass must override `GetWidgetHash()` with its own unique string.**
- `src/mayaRiggingTools/core/mayaUtilities.py` — shared `maya.cmds` helpers: controller creation (FK circle, IK box, plus shape via `mel.eval` curve commands), `GetParent`, and `MVector` position get/set helpers.
- `src/mayaRiggingTools/tools/` — individual tools. Pattern (see `limbRigger.py`): a plain logic class (`LimbRigger`) that does the Maya work and raises a tool-specific exception, plus a `QMayaWidget` subclass that drives it and shows exceptions in `QMessageBox`.
- Because tools are re-`exec`'d each time the shelf button is clicked, tools call `importlib.reload()` on core modules they depend on so edits are picked up without restarting Maya. Keep that pattern when adding dependencies on `core` modules that are under active editing.

## Conventions

- Rig node naming: animator controls are `ac_fk_<joint>` / `ac_ik_<joint>`, each controller has a parent offset group `<ctrl>_grp`, IK handles are `ikHandle_<nameBase>`, and a finished rig is grouped under `<nameBase>_rig_grp`.
- IK/FK switching uses an `ikfk_blend` attribute (0 = FK, 1 = IK) wired with `mc.expression`.
- Functions and methods use PascalCase; `maya.cmds` is imported as `mc`.

## Feature requests

`devlog/requestNN_<description>.md` files hold feature requests written by the user. "do requestNN" means implement the request in that file.

## Vendor / environment

- `vendor/mayaSDK/` contains Maya, PySide6, shiboken6, and pymel **stubs for IDE autocompletion only** — not shipped or used at runtime, and should not be edited.
- `.env` sets `PYTHONPATH=./src;./vendor/mayaSDK` and `.vscode/settings.json` enables it for the VS Code Python terminal.

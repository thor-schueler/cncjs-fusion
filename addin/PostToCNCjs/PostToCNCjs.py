"""Fusion add-in that posts operations straight into the watch directory of cncjs."""

import traceback

import adsk.core

from .events import connect
from .post_command import create_post_dialog

WORKSPACE_ID = 'CAMEnvironment'
PANEL_ID = 'CAMActionPanel'
POST_PROCESS_ID = 'IronPostProcess'  # the button of Fusion that ours is placed next to
COMMAND_ID = 'cncjsPost'

_handlers = []
_open_dialog = None  # keeps the handlers of the dialog alive while it is open


def _remove_button(ui):
    """
    @brief Removes the button, also one that is left from a run that ended with an error.
    @param ui - the user interface of Fusion
    """
    panel = ui.workspaces.itemById(WORKSPACE_ID).toolbarPanels.itemById(PANEL_ID)
    for item in (panel.controls.itemById(COMMAND_ID), ui.commandDefinitions.itemById(COMMAND_ID)):
        if item:
            item.deleteMe()


def _open_post_dialog(args):
    global _open_dialog
    _open_dialog = create_post_dialog(args.command)


def run(_context):
    """
    @brief Adds the button. Called by Fusion when the add-in starts.
    """
    ui = adsk.core.Application.get().userInterface
    try:
        _remove_button(ui)
        definition = ui.commandDefinitions.addButtonDefinition(
            COMMAND_ID, 'Post to CNCjs', 'Posts operations straight into the watch directory of cncjs.',
            'resources/post')
        connect(definition.commandCreated, adsk.core.CommandCreatedEventHandler, _open_post_dialog, _handlers)
        panel = ui.workspaces.itemById(WORKSPACE_ID).toolbarPanels.itemById(PANEL_ID)
        control = panel.controls.addCommand(definition, POST_PROCESS_ID, False)
        control.isPromotedByDefault = True
        control.isPromoted = True
    except Exception:  # must not reach Fusion
        ui.messageBox(traceback.format_exc(), 'Post to CNCjs')


def stop(_context):
    """
    @brief Removes the button. Called by Fusion when the add-in stops.
    """
    ui = adsk.core.Application.get().userInterface
    try:
        _remove_button(ui)
        _handlers.clear()
    except Exception:  # must not reach Fusion
        ui.messageBox(traceback.format_exc(), 'Post to CNCjs')

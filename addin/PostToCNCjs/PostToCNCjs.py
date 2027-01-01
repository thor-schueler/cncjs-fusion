"""Fusion add-in that posts operations straight into the watch directory of cncjs."""

import traceback

import adsk.core

from .events import connect
from .post_command import create_post_dialog
from .settings_command import COMMAND_ID as SETTINGS_ID
from .settings_command import TITLE as SETTINGS_TITLE
from .settings_command import SettingsDialog

WORKSPACE_ID = 'CAMEnvironment'
PANEL_ID = 'CAMActionPanel'
POST_PROCESS_ID = 'IronPostProcess'  # the button of Fusion that ours is placed next to
COMMANDS = (
    ('cncjsPost', 'Post to CNCjs', 'Posts operations straight into the watch directory of cncjs.',
     'resources/post', create_post_dialog),
    (SETTINGS_ID, SETTINGS_TITLE, 'Sets the address of cncjs and the post that the add-in uses.',
     'resources/settings', SettingsDialog),
)

_handlers = []
_open_dialog = None  # keeps the handlers of the dialog alive while it is open


def _remove_buttons(ui):
    """
    @brief Removes the buttons, also those that are left from a run that ended with an error.
    @param ui - the user interface of Fusion
    """
    panel = ui.workspaces.itemById(WORKSPACE_ID).toolbarPanels.itemById(PANEL_ID)
    for command_id, *_ in COMMANDS:
        for item in (panel.controls.itemById(command_id), ui.commandDefinitions.itemById(command_id)):
            if item:
                item.deleteMe()


def _add_button(ui, command_id, name, tooltip, resources, create_dialog):
    definition = ui.commandDefinitions.addButtonDefinition(command_id, name, tooltip, resources)

    def open_dialog(args):
        global _open_dialog
        _open_dialog = create_dialog(args.command)

    connect(definition.commandCreated, adsk.core.CommandCreatedEventHandler, open_dialog, _handlers)
    panel = ui.workspaces.itemById(WORKSPACE_ID).toolbarPanels.itemById(PANEL_ID)
    return panel.controls.addCommand(definition, POST_PROCESS_ID, False)


def run(_context):
    """
    @brief Adds the buttons. Called by Fusion when the add-in starts.
    """
    ui = adsk.core.Application.get().userInterface
    try:
        _remove_buttons(ui)
        for command in reversed(COMMANDS):  # each button is placed directly after Post Process
            control = _add_button(ui, *command)
        control.isPromotedByDefault = True
        control.isPromoted = True
    except Exception:  # must not reach Fusion
        ui.messageBox(traceback.format_exc(), 'Post to CNCjs')


def stop(_context):
    """
    @brief Removes the buttons. Called by Fusion when the add-in stops.
    """
    ui = adsk.core.Application.get().userInterface
    try:
        _remove_buttons(ui)
        _handlers.clear()
    except Exception:  # must not reach Fusion
        ui.messageBox(traceback.format_exc(), 'Post to CNCjs')

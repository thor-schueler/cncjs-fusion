"""The dialog with the settings of the add-in."""

import adsk.cam
import adsk.core

from . import posting, settings
from .cncjs_client import CncjsClient, CncjsError
from .events import connect

COMMAND_ID = 'cncjsSettings'
TITLE = 'Post to CNCjs Settings'
MENU_PATH = f'Actions > {TITLE}'  # where the user finds it in the Manufacture workspace


class SettingsDialog:
    """One opened settings dialog."""

    def __init__(self, command):
        """
        @brief Creates the inputs.
        @param command - the command that Fusion has created
        """
        self._handlers = []
        current = settings.load_settings()
        inputs = command.commandInputs
        command.okButtonText = 'Save'

        self._server = inputs.addStringValueInput('server', 'Server address', current.server)
        self._server.tooltip = 'The address that you open cncjs with, e.g. https://cnc-pi.local'
        self._user_name = inputs.addStringValueInput('userName', 'User name', current.user_name)
        self._user_name.tooltip = 'Leave empty if cncjs has no user accounts.'
        self._password = inputs.addStringValueInput('password', 'Password', settings.session_password)
        self._password.isPassword = True
        self._password.tooltip = 'Only kept until Fusion is closed.'

        product = adsk.core.Application.get().activeDocument.products.itemByProductType('CAMProductType')
        cam = adsk.cam.CAM.cast(product)
        self._posts = posting.list_posts(cam) if cam else []
        selected = posting.find_post(self._posts, current.post_location, current.post_file)
        self._post = inputs.addDropDownCommandInput(
            'post', 'Post', adsk.core.DropDownStyles.TextListDropDownStyle)
        for post in self._posts:
            self._post.listItems.add(post.label, post is selected)

        connect(command.validateInputs, adsk.core.ValidateInputsEventHandler, self._validate, self._handlers)
        connect(command.execute, adsk.core.CommandEventHandler, self._save, self._handlers)

    def _validate(self, args):
        args.areInputsValid = self._server.value.strip().lower().startswith(('http://', 'https://'))

    def _save(self, _args):
        current = settings.load_settings()
        current.server = self._server.value.strip().rstrip('/')
        current.user_name = self._user_name.value
        item = self._post.selectedItem
        if item:
            post = self._posts[item.index]
            current.post_location, current.post_file = post.location, post.file
        settings.save_settings(current)
        settings.session_password = self._password.value

        try:
            CncjsClient(current.server, current.user_name, settings.session_password)
            message = f'Saved. The connection to {current.server} works.'
        except CncjsError as error:
            message = f'Saved, but there is a problem:\n\n{error}'
        adsk.core.Application.get().userInterface.messageBox(message, TITLE)

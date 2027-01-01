"""The dialog that lists the operations and posts them to cncjs."""

import html
import os
import shutil
import tempfile
import time
from dataclasses import dataclass, field

import adsk.cam
import adsk.core

from . import posting, settings
from .cncjs_client import CncjsClient, CncjsError
from .events import connect
from .program_files import ProgramFile, find_unmatched, plan_files

TITLE = 'Post to CNCjs'
MAX_UNMATCHED = 8


@dataclass
class OperationRow:
    operation: adsk.cam.Operation
    setup_name: str
    file: ProgramFile
    problem: str  # the reason why it cannot be posted, or an empty string
    checkbox: adsk.core.BoolValueCommandInput = None
    file_cell: adsk.core.TextBoxCommandInput = None
    status_cell: adsk.core.TextBoxCommandInput = None


@dataclass
class SetupRow:
    rows: list = field(default_factory=list)
    checkbox: adsk.core.BoolValueCommandInput = None

    @property
    def folder(self):
        return self.rows[0].file.folder

    def postable(self):
        return [row for row in self.rows if not row.problem]


def find_problem(operation):
    """
    @brief Finds out why an operation cannot be posted.
    @param operation - the operation
    @return the reason, or an empty string
    """
    if operation.isSuppressed:
        return 'Suppressed'
    if operation.isGenerating:
        return 'Generating'
    if not operation.hasToolpath:
        return 'No toolpath'
    if not operation.isToolpathValid:
        return 'Outdated toolpath'
    return ''


def collect_selected(container, is_selected):
    """
    @brief Collects the operations that are selected in the browser, directly or with a parent.
    @param container - a setup, folder or pattern
    @param is_selected - True if the container or one of its parents is selected
    @return the IDs of the operations
    """
    selected = set()
    for child in container.children:
        operation = adsk.cam.Operation.cast(child)
        if operation:
            if is_selected or operation.isSelected:
                selected.add(operation.operationId)
        elif hasattr(child, 'children'):
            selected |= collect_selected(child, is_selected or child.isSelected)
    return selected


class PostDialog:
    """One opened dialog."""

    def __init__(self, command, cam, document_name):
        """
        @brief Reads the operations, creates the inputs and connects to cncjs.
        @param command - the command that Fusion has created
        @param cam - the CAM product of the document
        @param document_name - the name that Fusion shows
        """
        self._handlers = []
        self._cam = cam
        self._settings = settings.load_settings()
        self._posts = posting.list_posts(cam)
        self._post = posting.find_post(self._posts, self._settings.post_location, self._settings.post_file)
        self._client = None  # only set while the connection matches the settings in the dialog
        self._existing = {}  # the file names in cncjs by folder

        self._setups = self._read_setups(document_name)
        self._create_inputs(command)
        if self._settings.server:
            self._connect()
        else:
            self._show_disconnected('Enter the server address in the settings below and click Connect.')
        self._settings_group.isExpanded = not (self._client and self._post)

        connect(command.inputChanged, adsk.core.InputChangedEventHandler, self._input_changed, self._handlers)
        connect(command.validateInputs, adsk.core.ValidateInputsEventHandler, self._validate, self._handlers)
        connect(command.execute, adsk.core.CommandEventHandler, self._execute, self._handlers)
        connect(command.destroy, adsk.core.CommandEventHandler, self._close, self._handlers)

    def _read_setups(self, document_name):
        setups = list(self._cam.setups)
        operations = [list(setup.allOperations) for setup in setups]
        plan = plan_files(document_name, [
            (setup.name, [operation.name for operation in group])
            for setup, group in zip(setups, operations)])
        return [
            (setup, SetupRow([
                OperationRow(operation, setup.name, file, find_problem(operation))
                for operation, file in zip(group, files)]))
            for setup, group, files in zip(setups, operations, plan) if files]

    def _create_inputs(self, command):
        """
        @brief Creates the inputs. What depends on cncjs or the post is filled in by _update_files.
        @param command - the command that Fusion has created
        """
        command.okButtonText = 'Post'
        command.setDialogInitialSize(620, 600)
        command.setDialogMinimumSize(460, 300)
        inputs = command.commandInputs

        selected = set()
        for setup, _ in self._setups:
            selected |= collect_selected(setup, setup.isSelected)

        table = inputs.addTableCommandInput('operations', 'Operations', 4, '1:6:8:5')
        table.maximumVisibleRows = 16
        line = 0

        def add_line(key, checkbox, *texts):
            # The last text also uses the columns that are left.
            nonlocal line
            table.addCommandInput(checkbox, line, 0)
            cells = []
            for column, text in enumerate(texts, 1):
                cells.append(inputs.addTextBoxCommandInput(f'text_{key}_{column}', '', text, 1, True))
                more_columns = 3 - column if column == len(texts) else 0
                table.addCommandInput(cells[-1], line, column, 0, more_columns)
            line += 1
            return cells

        for setup_index, (setup, setup_row) in enumerate(self._setups):
            setup_row.checkbox = inputs.addBoolValueInput(f'setup_{setup_index}', '', True, '', False)
            setup_row.checkbox.isEnabled = bool(setup_row.postable())
            _, folder_cell = add_line(
                f'setup_{setup_index}', setup_row.checkbox,
                f'<b>{html.escape(setup.name)}</b>', html.escape(f'{setup_row.folder}/'))
            folder_cell.tooltip = f'{setup_row.folder}/'  # a long name may not fit into the table
            for row_index, row in enumerate(setup_row.rows):
                key = f'{setup_index}_{row_index}'
                is_ticked = not row.problem and (not selected or row.operation.operationId in selected)
                row.checkbox = inputs.addBoolValueInput(f'operation_{key}', '', True, '', is_ticked)
                row.checkbox.isEnabled = not row.problem
                _, row.file_cell, row.status_cell = add_line(
                    key, row.checkbox, html.escape(row.operation.name), '', row.problem)
            self._update_setup(setup_row)

        self._status = inputs.addTextBoxCommandInput('status', 'cncjs', '', 2, True)
        self._unmatched = inputs.addTextBoxCommandInput('unmatched', 'Without operation', '', 4, True)
        self._unmatched.tooltip = 'These files in cncjs do not match an operation. They are not changed.'

        self._settings_group = inputs.addGroupCommandInput('settings', 'Settings')
        children = self._settings_group.children
        self._server = children.addStringValueInput('server', 'Server address', self._settings.server)
        self._server.tooltip = 'The address that you open cncjs with, e.g. https://cnc-pi.local'
        self._user_name = children.addStringValueInput('userName', 'User name', self._settings.user_name)
        self._user_name.tooltip = 'Leave empty if cncjs has no user accounts.'
        self._password = children.addStringValueInput('password', 'Password', settings.session_password)
        self._password.isPassword = True
        self._password.tooltip = 'Only kept until Fusion is closed.'
        self._connect_button = children.addBoolValueInput('connect', 'Connection', False, '', False)
        self._connect_button.text = 'Connect'
        self._connect_button.tooltip = 'Connects to cncjs and saves the settings above.'
        self._post_list = children.addDropDownCommandInput(
            'post', 'Post', adsk.core.DropDownStyles.TextListDropDownStyle)
        for post in self._posts:
            self._post_list.listItems.add(post.label, post is self._post)

    def _connect(self):
        """
        @brief Connects to cncjs with the settings in the dialog and lists the files of each setup.
        """
        server = self._server.value.strip().rstrip('/')
        self._close()
        self._existing = {}
        client = None
        try:
            client = CncjsClient(server, self._user_name.value, self._password.value)
            for _, setup_row in self._setups:
                self._existing[setup_row.folder] = client.list_files(setup_row.folder)
        except CncjsError as error:
            if client:
                client.close()
            self._show_disconnected(str(error))
            return
        self._client = client
        self._settings.server = server
        self._settings.user_name = self._user_name.value
        settings.save_settings(self._settings)
        settings.session_password = self._password.value
        self._status.formattedText = f'Connected to {html.escape(server)}'
        self._update_files()

    def _close(self, _args=None):
        """
        @brief Closes the connection to cncjs, also when Fusion closes the dialog.
        """
        if self._client:
            self._client.close()
            self._client = None

    def _show_disconnected(self, reason):
        """
        @brief Shows that there is no connection. Posting is not possible then.
        @param reason - what the user has to know or to do
        """
        self._close()
        self._existing = {}
        self._status.formattedText = f'<b>Not connected.</b> {html.escape(reason)}'
        self._update_files()

    def _update_files(self):
        """
        @brief Shows the file names and what happens to them in cncjs.
        """
        extension = posting.read_extension(self._post) if self._post else '.nc'
        unmatched = []
        for _, setup_row in self._setups:
            existing = self._existing.get(setup_row.folder, [])
            for row in setup_row.rows:
                file_name = row.file.stem + extension
                row.file_cell.formattedText = html.escape(file_name)
                if not row.problem:
                    status = 'Replaces' if file_name in existing else 'New'
                    row.status_cell.formattedText = status if self._client else ''
            unmatched += [f'{setup_row.folder}/{name}'
                          for name in find_unmatched(existing, [row.file for row in setup_row.rows])]
        lines = [html.escape(path) for path in unmatched[:MAX_UNMATCHED]]
        if len(unmatched) > MAX_UNMATCHED:
            lines.append(f'and {len(unmatched) - MAX_UNMATCHED} more')
        self._unmatched.formattedText = '<br>'.join(lines)
        self._unmatched.isVisible = bool(lines)

    def _ticked_rows(self):
        return [row for _, setup_row in self._setups for row in setup_row.postable() if row.checkbox.value]

    @staticmethod
    def _update_setup(setup_row):
        postable = setup_row.postable()
        setup_row.checkbox.value = bool(postable) and all(row.checkbox.value for row in postable)

    def _input_changed(self, args):
        input_id = args.input.id
        if input_id == self._connect_button.id:
            self._connect_button.value = False  # it is a button, not a switch
            self._connect()
        elif input_id in (self._server.id, self._user_name.id, self._password.id):
            # The list must not show the files of another server than the one that is posted to.
            self._show_disconnected('Click Connect to use the changed settings.')
        elif input_id == self._post_list.id:
            self._post = self._posts[self._post_list.selectedItem.index]
            self._update_files()
        else:
            self._tick_changed(input_id)

    def _tick_changed(self, input_id):
        for _, setup_row in self._setups:
            if input_id == setup_row.checkbox.id:
                for row in setup_row.postable():
                    row.checkbox.value = setup_row.checkbox.value
            elif any(input_id == row.checkbox.id for row in setup_row.rows):
                self._update_setup(setup_row)

    def _validate(self, args):
        args.areInputsValid = bool(self._client and self._post and self._ticked_rows())

    def _execute(self, _args):
        ui = adsk.core.Application.get().userInterface
        self._settings.post_location, self._settings.post_file = self._post.location, self._post.file
        settings.save_settings(self._settings)
        rows = self._ticked_rows()
        uploaded = []
        failures = []
        was_cancelled = False
        self._posting_time = self._upload_time = 0.0

        progress = ui.createProgressDialog()
        progress.isCancelButtonShown = True
        progress.show(TITLE, 'Starting', 0, len(rows), 0)
        temp_folder = tempfile.mkdtemp(prefix='cncjs-')
        try:
            for index, row in enumerate(rows):
                adsk.doEvents()
                if progress.wasCancelled:
                    was_cancelled = True
                    break
                progress.message = f'{row.setup_name} - {row.operation.name}\n%v of %m'
                progress.progressValue = index
                try:
                    uploaded.append(self._post_and_upload(row, index, temp_folder))
                except (posting.PostingError, CncjsError, RuntimeError, OSError) as error:
                    # RuntimeError is an error of Fusion. The other operations are independent.
                    failures.append(f'{row.setup_name} - {row.operation.name}: {error}')
        finally:
            progress.hide()
            shutil.rmtree(temp_folder, ignore_errors=True)

        adsk.core.Application.get().log(
            f'{TITLE}: posting {self._posting_time:.1f} s, upload {self._upload_time:.1f} s')
        self._show_result(ui, len(rows), uploaded, failures, was_cancelled)

    def _post_and_upload(self, row, index, temp_folder):
        """
        @brief Posts one operation and uploads the result.
        @param row - the row of the operation
        @param index - the position in this run, for a unique folder
        @param temp_folder - the folder for the local files of this run
        @return the path in the watch directory
        """
        folder = os.path.join(temp_folder, str(index))
        os.mkdir(folder)
        start = time.monotonic()
        program = posting.post_operation(
            self._cam, row.operation, self._post, 1001 + index,
            f'{row.setup_name} - {row.operation.name}', folder)
        with open(program, 'rb') as file:
            content = file.read()
        path = row.file.path(os.path.splitext(program)[1])
        posted = time.monotonic()
        self._client.upload(path, content)
        self._posting_time += posted - start
        self._upload_time += time.monotonic() - posted
        return path

    @staticmethod
    def _show_result(ui, total, uploaded, failures, was_cancelled):
        lines = [f'{len(uploaded)} of {total} programs uploaded to cncjs.']
        if was_cancelled:
            lines.append('Cancelled. The remaining programs were not posted.')
        if failures:
            lines += ['', 'Not uploaded:'] + failures
        if uploaded:
            lines += ['', 'A program that is already loaded in cncjs stays the old one until you load it again.']
        icon = adsk.core.MessageBoxIconTypes.WarningIconType if failures or was_cancelled \
            else adsk.core.MessageBoxIconTypes.InformationIconType
        ui.messageBox('\n'.join(lines), TITLE, adsk.core.MessageBoxButtonTypes.OKButtonType, icon)


def create_post_dialog(command):
    """
    @brief Opens the dialog, or explains what is missing.
    @param command - the command that Fusion has created
    @return the dialog, or None
    """
    app = adsk.core.Application.get()
    document = app.activeDocument
    cam = adsk.cam.CAM.cast(document.products.itemByProductType('CAMProductType')) if document else None
    if not cam or not any(setup.allOperations.count for setup in cam.setups):
        app.userInterface.messageBox('This document has no operations.', TITLE)
        return None
    return PostDialog(command, cam, document.name)

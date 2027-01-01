"""The dialog that lists the operations and posts them to cncjs."""

import html
import os
import shutil
import tempfile
from dataclasses import dataclass, field

import adsk.cam
import adsk.core

from . import posting, settings
from .cncjs_client import CncjsClient, CncjsError
from .events import connect
from .program_files import ProgramFile, find_unmatched, plan_files
from .settings_command import COMMAND_ID as SETTINGS_ID
from .settings_command import MENU_PATH as SETTINGS_PATH

TITLE = 'Post to CNCjs'
MAX_UNMATCHED = 8


@dataclass
class OperationRow:
    operation: adsk.cam.Operation
    setup_name: str
    file: ProgramFile
    problem: str  # the reason why it cannot be posted, or an empty string
    checkbox: adsk.core.BoolValueCommandInput = None


@dataclass
class SetupRow:
    rows: list = field(default_factory=list)
    checkbox: adsk.core.BoolValueCommandInput = None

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
        @brief Reads the operations, connects to cncjs and creates the inputs.
        @param command - the command that Fusion has created
        @param cam - the CAM product of the document
        @param document_name - the name that Fusion shows
        """
        self._handlers = []
        self._cam = cam
        self._settings = settings.load_settings()
        self._post = posting.find_post(
            posting.list_posts(cam), self._settings.post_location, self._settings.post_file)
        self._client = None

        self._setups = self._read_setups(document_name)
        problem, existing = self._connect()
        self._create_inputs(command, problem, existing)

        connect(command.inputChanged, adsk.core.InputChangedEventHandler, self._input_changed, self._handlers)
        connect(command.validateInputs, adsk.core.ValidateInputsEventHandler, self._validate, self._handlers)
        connect(command.execute, adsk.core.CommandEventHandler, self._execute, self._handlers)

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
            for setup, group, files in zip(setups, operations, plan)]

    def _connect(self):
        """
        @brief Connects to cncjs and lists the files of each setup.
        @return the problem or an empty string, and the file names by folder
        """
        existing = {}
        try:
            self._client = CncjsClient(
                self._settings.server, self._settings.user_name, settings.session_password)
            for _, setup_row in self._setups:
                if setup_row.rows:
                    folder = setup_row.rows[0].file.folder
                    existing[folder] = self._client.list_files(folder)
            return '', existing
        except CncjsError as error:
            self._client = None
            return str(error), {}

    def _create_inputs(self, command, problem, existing):
        command.okButtonText = 'Post'
        command.setDialogInitialSize(620, 560)
        command.setDialogMinimumSize(460, 300)
        inputs = command.commandInputs
        extension = posting.read_extension(self._post) if self._post else '.nc'

        selected = set()
        for setup, _ in self._setups:
            selected |= collect_selected(setup, setup.isSelected)

        table = inputs.addTableCommandInput('operations', 'Operations', 4, '1:6:8:5')
        table.maximumVisibleRows = 16
        cells = command.commandInputs
        line = 0

        def add_line(key, checkbox, *texts):
            nonlocal line
            table.addCommandInput(checkbox, line, 0)
            for column, text in enumerate(texts, 1):
                cell = cells.addTextBoxCommandInput(f'text_{key}_{column}', '', text, 1, True)
                table.addCommandInput(cell, line, column)
            line += 1

        for setup_index, (setup, setup_row) in enumerate(self._setups):
            if not setup_row.rows:
                continue
            folder = setup_row.rows[0].file.folder
            setup_row.checkbox = cells.addBoolValueInput(f'setup_{setup_index}', '', True, '', False)
            setup_row.checkbox.isEnabled = bool(setup_row.postable())
            add_line(f'setup_{setup_index}', setup_row.checkbox,
                     f'<b>{html.escape(setup.name)}</b>', html.escape(f'{folder}/'), '')
            for row_index, row in enumerate(setup_row.rows):
                key = f'{setup_index}_{row_index}'
                is_ticked = not row.problem and (not selected or row.operation.operationId in selected)
                row.checkbox = cells.addBoolValueInput(f'operation_{key}', '', True, '', is_ticked)
                row.checkbox.isEnabled = not row.problem
                file_name = row.file.stem + extension
                status = row.problem
                if not status and self._client:
                    status = 'Replaces' if file_name in existing[folder] else 'New'
                add_line(key, row.checkbox, html.escape(row.operation.name), html.escape(file_name), status)
            self._update_setup(setup_row)

        if self._client:
            server_text = f'{html.escape(self._settings.server)} (connected)'
        else:
            server_text = f'<b>Not connected.</b> {html.escape(problem)}<br>Settings: {html.escape(SETTINGS_PATH)}'
        inputs.addTextBoxCommandInput('server', 'Server', server_text, 1 if self._client else 4, True)
        post_text = html.escape(self._post.label) if self._post else \
            f'<b>Not found.</b> Choose a post in {html.escape(SETTINGS_PATH)}.'
        inputs.addTextBoxCommandInput('post', 'Post', post_text, 1 if self._post else 2, True)

        unmatched = [
            f'{setup_row.rows[0].file.folder}/{name}'
            for _, setup_row in self._setups if setup_row.rows
            for name in find_unmatched(existing.get(setup_row.rows[0].file.folder, []),
                                       [row.file for row in setup_row.rows])]
        if unmatched:
            lines = [html.escape(path) for path in unmatched[:MAX_UNMATCHED]]
            if len(unmatched) > MAX_UNMATCHED:
                lines.append(f'and {len(unmatched) - MAX_UNMATCHED} more')
            unmatched_input = inputs.addTextBoxCommandInput(
                'unmatched', 'Without operation', '<br>'.join(lines), min(len(lines), 5), True)
            unmatched_input.tooltip = 'These files in cncjs do not match an operation. They are not changed.'

    def _ticked_rows(self):
        return [row for _, setup_row in self._setups for row in setup_row.postable() if row.checkbox.value]

    @staticmethod
    def _update_setup(setup_row):
        postable = setup_row.postable()
        setup_row.checkbox.value = bool(postable) and all(row.checkbox.value for row in postable)

    def _input_changed(self, args):
        for _, setup_row in self._setups:
            if not setup_row.checkbox:
                continue
            if args.input.id == setup_row.checkbox.id:
                for row in setup_row.postable():
                    row.checkbox.value = setup_row.checkbox.value
            elif any(args.input.id == row.checkbox.id for row in setup_row.rows):
                self._update_setup(setup_row)

    def _validate(self, args):
        args.areInputsValid = bool(self._client and self._post and self._ticked_rows())

    def _execute(self, _args):
        ui = adsk.core.Application.get().userInterface
        rows = self._ticked_rows()
        uploaded = []
        failures = []
        was_cancelled = False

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
        program = posting.post_operation(
            self._cam, row.operation, self._post, 1001 + index,
            f'{row.setup_name} - {row.operation.name}', folder)
        with open(program, 'rb') as file:
            content = file.read()
        path = row.file.path(os.path.splitext(program)[1])
        self._client.upload(path, content)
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
    @return an object that must be kept while the command is active, or None
    """
    app = adsk.core.Application.get()
    document = app.activeDocument
    cam = adsk.cam.CAM.cast(document.products.itemByProductType('CAMProductType')) if document else None
    if not cam or not any(setup.allOperations.count for setup in cam.setups):
        app.userInterface.messageBox('This document has no operations.', TITLE)
        return None
    if not settings.load_settings().server:
        app.userInterface.messageBox(
            'The add-in does not know the address of cncjs yet. Enter it in the settings of the add-in, '
            f'which open now.\n\nLater, you find them under {SETTINGS_PATH}.', TITLE)
        # This command has no inputs, so Fusion executes it at once. The settings can then follow.
        handlers = []
        connect(command.execute, adsk.core.CommandEventHandler,
                lambda _: app.userInterface.commandDefinitions.itemById(SETTINGS_ID).execute(), handlers)
        return handlers
    return PostDialog(command, cam, document.name)

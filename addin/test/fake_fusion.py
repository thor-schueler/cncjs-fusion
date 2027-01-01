"""Stand-in for Fusion's API. It shows that the add-in works as documented, not how Fusion behaves."""

import os
import sys
import threading
import time
import types


class Event:
    def __init__(self):
        self.handlers = []

    def add(self, handler):
        self.handlers.append(handler)

    def fire(self, **args):
        args = types.SimpleNamespace(**args)
        for handler in self.handlers:
            handler.notify(args)
        return args


class Collection(list):
    @property
    def count(self):
        return len(self)

    def itemById(self, item_id):
        return next((item for item in self if item.id == item_id), None)


class Operation:
    def __init__(self, name, **state):
        self.name = name
        self.operationId = id(self)
        self.isSelected = self.isSuppressed = self.isGenerating = False
        self.hasToolpath = self.isToolpathValid = True
        self.behavior = 'late'
        self.__dict__.update(state)

    @classmethod
    def cast(cls, item):
        return item if isinstance(item, cls) else None


class Container:
    """A setup, folder or pattern."""

    def __init__(self, name, children, is_selected=False):
        self.name, self.children, self.isSelected = name, children, is_selected

    @property
    def allOperations(self):
        result = Collection()
        for child in self.children:
            result += [child] if isinstance(child, Operation) else child.allOperations
        return result


class Cam:
    def __init__(self, setups, personal, generic):
        self.setups = Collection(setups)
        self.personalPostFolder, self.genericPostFolder = personal, generic
        self.posted = []

    @classmethod
    def cast(cls, item):
        return item

    def postProcess(self, operation, post_input):
        assert post_input.name.isdigit() and not post_input.isOpenInEditor
        assert os.listdir(post_input.folder) == []
        self.posted.append((operation.name, post_input))
        target = os.path.join(post_input.folder, post_input.name + '.nc')
        gcode = f'({post_input.programComment})\nG21\nG1 X1\nM30\n'

        def write(name, text):
            with open(name, 'w', encoding='utf-8', newline='') as file:
                file.write(text)
        if operation.behavior == 'error':
            raise RuntimeError('3 : internal error')
        if operation.behavior == 'refused':
            return False
        if operation.behavior == 'failed':
            write(target + '.failed', '')
            write(target[:-3] + '.log', 'Information: x\nError: Tool is too long\n')
        elif operation.behavior == 'incomplete':
            write(target, gcode[:-4])
        elif operation.behavior == 'late':  # appears after the call, in two parts
            def write_late():
                time.sleep(0.05)
                write(target, gcode[:10])
                time.sleep(0.05)
                write(target, gcode)
            threading.Thread(target=write_late).start()
        return True


class Input(types.SimpleNamespace):
    pass


class Inputs(Collection):
    def _add(self, **values):
        item = Input(isEnabled=True, tooltip='', **values)
        assert not self.itemById(item.id), f'{item.id} exists already'
        self.append(item)
        return item

    def addStringValueInput(self, item_id, name, value):
        return self._add(id=item_id, name=name, value=value)

    def addBoolValueInput(self, item_id, name, is_checkbox, folder, value):
        return self._add(id=item_id, name=name, value=value)

    def addTextBoxCommandInput(self, item_id, name, text, lines, is_read_only):
        return self._add(id=item_id, name=name, formattedText=text, isVisible=True)

    def addGroupCommandInput(self, item_id, name):  # a name of Fusion
        return self._add(id=item_id, name=name, children=Inputs(), isExpanded=True)

    def addTableCommandInput(self, item_id, name, columns, ratio):
        table = self._add(id=item_id, name=name, cells={})

        def add(item, row, column, more_rows=0, more_columns=0):
            assert more_rows == 0, 'Fusion does not support this'
            table.cells[row, column] = item
            for covered in range(column + 1, column + 1 + more_columns):
                table.cells[row, covered] = Input(formattedText='', tooltip='')

        table.addCommandInput = add
        return table

    def addDropDownCommandInput(self, item_id, name, style):
        drop_down = self._add(id=item_id, name=name, selectedItem=None)
        items = []

        def add(label, is_selected):
            items.append(Input(name=label, index=len(items)))
            if is_selected:
                drop_down.selectedItem = items[-1]
        drop_down.listItems = Input(add=add, items=items)
        return drop_down


class Command:
    def __init__(self):
        self.commandInputs = Inputs()
        self.inputChanged, self.validateInputs, self.execute, self.destroy = Event(), Event(), Event(), Event()
        self.setDialogInitialSize = self.setDialogMinimumSize = lambda width, height: None


class Progress:
    def __init__(self, cancel_after):
        self.cancel_after = cancel_after
        self.progressValue = -1
        self.is_open = False

    @property
    def wasCancelled(self):
        return self.cancel_after is not None and self.progressValue + 1 >= self.cancel_after

    def show(self, *_):
        self.is_open = True

    def hide(self):
        self.is_open = False


class PostInput:
    @classmethod
    def create(cls, name, post, folder, units):
        item = cls()
        item.name, item.post, item.folder = name, post, folder
        return item


class Fusion:
    """The running application."""

    def __init__(self):
        self.messages = []
        self.logs = []
        self.log = self.logs.append
        self.cancel_after = None
        self.progress = None
        self.definitions = Collection()
        self.controls = Collection()
        panel = Input(controls=self.controls)
        self.controls.addCommand = self._add_control
        self.definitions.addButtonDefinition = self._add_definition
        workspace = Input(toolbarPanels=Input(itemById=lambda _: panel))
        self.userInterface = Input(
            messageBox=lambda text, *_: self.messages.append(text),
            createProgressDialog=self._create_progress,
            commandDefinitions=self.definitions,
            workspaces=Input(itemById=lambda _: workspace))
        self.activeDocument = None

    def _create_progress(self):
        self.progress = Progress(self.cancel_after)
        return self.progress

    def _add_definition(self, item_id, name, tooltip, resources):
        folder = os.path.join(os.path.dirname(__file__), '..', 'PostToCNCjs', resources)
        assert os.path.isfile(os.path.join(folder, '16x16.png')) and os.path.isfile(os.path.join(folder, '32x32.png'))
        item = Input(id=item_id, commandCreated=Event())
        item.deleteMe = lambda: self.definitions.remove(item)
        self.definitions.append(item)
        return item

    def _add_control(self, definition, position, is_before):
        item = Input(id=definition.id)
        item.deleteMe = lambda: self.controls.remove(item)
        self.controls.insert(0, item)
        return item

    def open_document(self, name, cam):
        self.activeDocument = Input(name=name, products=Input(itemByProductType=lambda _: cam))

    def click(self, command_id):
        command = Command()
        self.definitions.itemById(command_id).commandCreated.fire(command=command)
        return command


fusion = Fusion()


def install():
    """
    @brief Makes the stand-in available as the module adsk.
    """
    adsk = types.ModuleType('adsk')
    adsk.doEvents = lambda: None
    adsk.core = types.ModuleType('adsk.core')
    adsk.cam = types.ModuleType('adsk.cam')
    for name in ('CommandCreated', 'Command', 'InputChanged', 'ValidateInputs'):
        setattr(adsk.core, f'{name}EventHandler', type(name, (), {}))
    adsk.core.Application = Input(get=lambda: fusion)
    adsk.core.BoolValueCommandInput = adsk.core.TextBoxCommandInput = Input
    adsk.core.DropDownStyles = Input(TextListDropDownStyle=1)
    adsk.core.MessageBoxButtonTypes = Input(OKButtonType=0)
    adsk.core.MessageBoxIconTypes = Input(WarningIconType=3, InformationIconType=2)
    adsk.cam.CAM, adsk.cam.Operation = Cam, Operation
    adsk.cam.PostProcessInput = PostInput
    adsk.cam.PostOutputUnitOptions = Input(DocumentUnitsOutput=0)
    sys.modules.update({'adsk': adsk, 'adsk.core': adsk.core, 'adsk.cam': adsk.cam})

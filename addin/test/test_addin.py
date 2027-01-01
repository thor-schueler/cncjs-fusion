"""Tests the add-in with a stand-in for Fusion against a cncjs server.

Usage: python addin/test/test_addin.py <server> <watch directory> [user password]
The watch directory must be empty. The tests delete their files at the end.
./make.sh test runs them with a stand-in for cncjs.
"""

import html
import os
import shutil
import sys
import tempfile
import unittest

sys.path[:0] = [os.path.dirname(__file__), os.path.join(os.path.dirname(__file__), '..')]
import fake_fusion
from fake_fusion import Cam, Container, Operation, fusion

fake_fusion.install()
from PostToCNCjs import PostToCNCjs as addin
from PostToCNCjs import posting, settings
from PostToCNCjs.program_files import clean_name, document_folder, plan_files

SERVER, WATCH, *LOGIN = sys.argv[1:] or ['', '']
USER, PASSWORD = LOGIN or ('', '')
posting.STABLE_TIME, posting.POLL_TIME = 0.15, 0.01  # the stand-in for Fusion is faster


class AddinTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp)
        os.environ['APPDATA'] = self.temp
        self.addCleanup(self.empty_watch_directory)
        self.personal, self.generic = os.path.join(self.temp, 'my'), os.path.join(self.temp, 'fusion')
        self.write(self.generic, 'grbl.cps', 'description = "Grbl";\nextension = "nc";\n')
        self.write(self.personal, 'grbl-cncjs.cps', '// >>>>> CNCJS UPLOAD\n')
        fusion.messages.clear()
        fusion.cancel_after = None
        settings.save_settings(settings.Settings(server=SERVER, user_name=USER))
        settings.session_password = PASSWORD
        addin.run(None)
        self.addCleanup(addin.stop, None)

    @staticmethod
    def empty_watch_directory():
        for name in os.listdir(WATCH):
            shutil.rmtree(os.path.join(WATCH, name))

    @staticmethod
    def write(folder, name, text=''):
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), 'w', encoding='utf-8') as file:
            file.write(text)

    def open(self, *setups, name='Bracket v12'):
        self.cam = Cam(setups, self.personal, self.generic)
        fusion.open_document(name, self.cam)
        return self.click()

    def click(self):
        command = fusion.click('cncjsPost')
        self.addCleanup(command.destroy.fire)
        return command

    @staticmethod
    def table(command):
        cells = command.commandInputs.itemById('operations').cells
        rows = max(row for row, _ in cells) + 1
        return [(cells[row, 0].value, *(html.unescape(cells[row, column].formattedText) for column in (1, 2, 3)))
                for row in range(rows)]

    @staticmethod
    def tick(command, item_id, value):
        item = command.commandInputs.itemById(item_id)
        item.value = value
        command.inputChanged.fire(input=item)

    @staticmethod
    def setting(command, item_id):
        return command.commandInputs.itemById('settings').children.itemById(item_id)

    def change_setting(self, command, item_id, value):
        item = self.setting(command, item_id)
        item.value = value
        command.inputChanged.fire(input=item)

    @staticmethod
    def status(command):
        return html.unescape(command.commandInputs.itemById('status').formattedText)

    @staticmethod
    def are_settings_open(command):
        return command.commandInputs.itemById('settings').isExpanded

    @staticmethod
    def can_post(command):
        return command.validateInputs.fire(areInputsValid=True).areInputsValid

    @staticmethod
    def stored():
        return sorted(os.path.relpath(os.path.join(folder, name), WATCH).replace(os.sep, '/')
                      for folder, _, names in os.walk(WATCH) for name in names)

    def two_setups(self, **first):
        return (Container('Setup1', [Operation('Rough Cut', **first), Operation('Drill')]),
                Container('Setup2', [Operation('Face')]))

    def test_buttons(self):
        self.assertEqual([control.id for control in fusion.controls], ['cncjsPost'])
        addin.run(None)  # left over from a run that ended with an error
        self.assertEqual(len(fusion.controls), 1)
        addin.stop(None)
        self.assertEqual((fusion.controls, fusion.definitions), ([], []))
        addin.run(None)

    def test_posts_all_setups(self):
        command = self.open(*self.two_setups())
        self.assertEqual(self.table(command), [
            (True, '<b>Setup1</b>', 'Bracket/Setup1/', ''),
            (True, 'Rough Cut', '01 Rough Cut.nc', 'New'),
            (True, 'Drill', '02 Drill.nc', 'New'),
            (True, '<b>Setup2</b>', 'Bracket/Setup2/', ''),
            (True, 'Face', '01 Face.nc', 'New')])
        self.assertEqual(self.status(command), f'Connected to {SERVER}')
        self.assertFalse(self.are_settings_open(command))
        self.assertFalse(command.commandInputs.itemById('unmatched').isVisible)
        self.assertTrue(self.can_post(command))
        command.execute.fire()
        self.assertEqual(self.stored(), [
            'Bracket/Setup1/01 Rough Cut.nc', 'Bracket/Setup1/02 Drill.nc', 'Bracket/Setup2/01 Face.nc'])
        with open(os.path.join(WATCH, 'Bracket/Setup1/02 Drill.nc'), encoding='utf-8') as file:
            self.assertEqual(file.read(), '(Setup1 - Drill)\nG21\nG1 X1\nM30\n')
        self.assertIn('3 of 3', fusion.messages[-1])
        self.assertFalse(fusion.progress.is_open)
        self.assertFalse([name for name in os.listdir(tempfile.gettempdir()) if name.startswith('cncjs-')])

    def test_selected_operation_keeps_its_number(self):
        first, second = self.two_setups()
        first.children[1].isSelected = True
        command = self.open(first, second)
        self.assertEqual([row[0] for row in self.table(command)], [False, False, True, False, False])
        command.execute.fire()
        self.assertEqual(self.stored(), ['Bracket/Setup1/02 Drill.nc'])

    def test_selected_setup_and_folder(self):
        command = self.open(Container('A', [Operation('1'), Container('F', [Operation('2'), Container('P', [Operation('3')])], True)]),
                            Container('B', [Operation('4')], True))
        self.assertEqual([row[0] for row in self.table(command)], [False, False, True, True, True, True])

    def test_setup_checkbox(self):
        command = self.open(*self.two_setups())
        self.tick(command, 'operation_0_0', False)
        self.assertEqual([row[0] for row in self.table(command)], [False, False, True, True, True])
        self.tick(command, 'setup_0', True)
        self.assertEqual([row[0] for row in self.table(command)], [True] * 5)
        self.tick(command, 'setup_0', False)
        self.tick(command, 'setup_1', False)
        self.assertFalse(self.can_post(command))

    def test_operations_that_cannot_be_posted(self):
        command = self.open(Container('S', [
            Operation('a', isSuppressed=True), Operation('b', hasToolpath=False, isSelected=True),
            Operation('c', isToolpathValid=False), Operation('d', isGenerating=True), Operation('e')]))
        self.assertEqual([row[3] for row in self.table(command)],
                         ['', 'Suppressed', 'No toolpath', 'Outdated toolpath', 'Generating', 'New'])
        self.assertFalse(self.can_post(command))  # only "b" is selected
        self.tick(command, 'setup_0', True)
        command.execute.fire()
        self.assertEqual(self.stored(), ['Bracket/S/05 e.nc'])

    def test_long_folder_name(self):
        command = self.open(Container('Side <A> & B', [Operation('a')]), name='A document with a long name v3')
        cells = command.commandInputs.itemById('operations').cells
        self.assertEqual(cells[0, 2].tooltip, self.table(command)[0][2])
        self.assertEqual(sorted(cells), [(row, column) for row in range(2) for column in range(4)])

    def test_replaces_and_lists_unmatched_files(self):
        self.write(os.path.join(WATCH, 'Bracket/Setup1'), '02 Drill.nc', 'old')
        self.write(os.path.join(WATCH, 'Bracket/Setup1'), '03 Old & worn.nc', 'old')
        command = self.open(*self.two_setups())
        self.assertEqual([row[3] for row in self.table(command)], ['', 'New', 'Replaces', '', 'New'])
        self.assertTrue(command.commandInputs.itemById('unmatched').isVisible)
        self.assertEqual(command.commandInputs.itemById('unmatched').formattedText, 'Bracket/Setup1/03 Old &amp; worn.nc')
        command.execute.fire()
        self.assertEqual(len(self.stored()), 4)
        with open(os.path.join(WATCH, 'Bracket/Setup1/02 Drill.nc'), encoding='utf-8') as file:
            self.assertIn('M30', file.read())

    def test_failures_do_not_stop_the_others(self):
        command = self.open(Container('S', [
            Operation('a', behavior='error'), Operation('b', behavior='refused'), Operation('c', behavior='failed'),
            Operation('d', behavior='incomplete'), Operation('e')]))
        command.execute.fire()
        self.assertEqual(self.stored(), ['Bracket/S/05 e.nc'])
        message = fusion.messages[-1]
        for text in ('1 of 5', 'S - a: 3 : internal error', 'S - b: Fusion did not',
                     'S - c: Fusion could not post the operation: Tool is too long', 'S - d: The NC file has no program end'):
            self.assertIn(text, message)

    def test_cancel(self):
        fusion.cancel_after = 1
        command = self.open(*self.two_setups())
        command.execute.fire()
        self.assertEqual(len(self.stored()), 1)
        self.assertIn('Cancelled', fusion.messages[-1])

    def test_special_characters(self):
        command = self.open(Container('Rück:seite', [Operation('Ø6 <Bohrung> 50% #1 & "x"')]), name='Gehäuse 1/2 v3')
        self.assertEqual(self.table(command)[1][1], 'Ø6 <Bohrung> 50% #1 & "x"')
        command.execute.fire()
        self.assertEqual(self.stored(), ['Gehäuse 1_2/Rück_seite/01 Ø6 _Bohrung_ 50% #1 & _x_.nc'], fusion.messages)

    def test_not_connected(self):
        for server, problem in (('http://localhost:9', 'Could not connect'), ('cnc-pi', 'Could not connect'),
                                (f'{SERVER}/nothing', 'Is this the address of cncjs?')):
            settings.save_settings(settings.Settings(server=server))
            command = self.open(*self.two_setups())
            self.assertIn(f'Not connected.</b> {problem}' if server == 'cnc-pi' else problem, self.status(command))
            self.assertTrue(self.are_settings_open(command))
            self.assertFalse(self.can_post(command))

    def test_first_use(self):
        os.remove(settings.settings_path())
        settings.session_password = ''
        command = self.open(*self.two_setups())
        self.assertEqual(fusion.messages, [])
        self.assertIn('Enter the server address', self.status(command))
        self.assertTrue(self.are_settings_open(command))
        self.assertEqual(self.table(command)[1], (True, 'Rough Cut', '01 Rough Cut.nc', ''))
        self.change_setting(command, 'server', f' {SERVER}/ ')
        self.change_setting(command, 'userName', USER)
        self.change_setting(command, 'password', PASSWORD)
        self.assertFalse(self.can_post(command))
        self.change_setting(command, 'connect', True)
        self.assertFalse(self.setting(command, 'connect').value)
        self.assertEqual(self.status(command), f'Connected to {SERVER}')
        self.assertEqual(self.table(command)[1][3], 'New')
        command.execute.fire()
        self.assertEqual(len(self.stored()), 3)
        with open(settings.settings_path(), encoding='utf-8') as file:
            self.assertFalse(PASSWORD and PASSWORD in file.read())
        self.assertFalse(self.are_settings_open(self.click()))

    def test_changed_server_needs_a_new_connection(self):
        self.write(os.path.join(WATCH, 'Bracket/Setup1'), '09 Old.nc', 'old')
        command = self.open(*self.two_setups())
        self.change_setting(command, 'server', 'http://localhost:9')
        self.assertFalse(self.can_post(command))
        self.assertEqual(self.table(command)[1][3], '')
        self.assertFalse(command.commandInputs.itemById('unmatched').isVisible)
        self.change_setting(command, 'connect', True)
        self.assertIn('Could not connect', self.status(command))
        self.assertEqual(settings.load_settings().server, SERVER)  # a wrong address is not saved
        self.change_setting(command, 'server', SERVER)
        self.change_setting(command, 'connect', True)
        self.assertTrue(self.can_post(command))

    def test_wrong_password(self):
        if PASSWORD:
            settings.session_password = 'wrong'
            self.assertIn('refused the user name or password', self.status(self.open(*self.two_setups())))

    def test_posts(self):
        self.write(self.personal, 'grbl.cps', 'extension = "gcode";')
        command = self.open(*self.two_setups())
        posts = self.setting(command, 'post')
        self.assertEqual([item.name for item in posts.listItems.items],
                         ['grbl.cps (My posts)', 'grbl.cps (Fusion library)'])  # not grbl-cncjs.cps
        self.assertEqual(self.table(command)[1][2], '01 Rough Cut.gcode')
        posts.selectedItem = posts.listItems.items[1]
        command.inputChanged.fire(input=posts)
        self.assertEqual(self.table(command)[1][2], '01 Rough Cut.nc')
        command.execute.fire()
        self.assertTrue(self.cam.posted[0][1].post.startswith(self.generic.replace(os.sep, '/')))
        self.assertEqual(settings.load_settings().post_location, 'fusion')

    def test_missing_post_and_operations(self):
        settings.save_settings(settings.Settings(server=SERVER, user_name=USER, post_location='local', post_file='gone.cps'))
        command = self.open(*self.two_setups())
        self.assertTrue(self.are_settings_open(command))
        self.assertFalse(self.can_post(command))
        self.assertIsNone(self.open(Container('S', [])).commandInputs.itemById('operations'))
        self.assertIn('no operations', fusion.messages[-1])

    def test_names(self):
        self.assertEqual(clean_name(' ..', 'x'), 'x')
        self.assertEqual(document_folder('Part v2 v10'), 'Part v2')
        plan = plan_files('D', [('A/B', ['x']), ('A:B', ['x'] * 100)])
        self.assertEqual(plan[0][0].path('.nc'), 'D/A_B/01 x.nc')
        self.assertEqual(plan[1][0].path('.nc'), 'D/A_B (2)/001 x.nc')

    def test_program_end(self):
        for end in ('M30', 'N50 M30', 'M2', 'M02', '%', 'M30\n%\n\n', 'M30 (end)'):
            self.assertTrue(posting.has_program_end(f'G1 X1\n{end}'), end)
        for end in ('G1 X1', 'M300', 'M20', 'G1 X1 (M30)'):
            self.assertFalse(posting.has_program_end(f'G21\n{end}'), end)


if __name__ == '__main__':
    if not SERVER:
        sys.exit(__doc__)
    if os.listdir(WATCH):
        sys.exit(f'{WATCH} is not empty. The tests only run with an empty watch directory.')
    unittest.main(argv=sys.argv[:1])

"""Checks the files that Fusion needs to load the add-in."""

import ast
import json
import os
import struct
import sys

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'PostToCNCjs')


def find_problems():
    """
    @brief Checks the manifest, the Python files and the icons.
    @return a list with a description of each problem
    """
    problems = []
    try:
        with open(os.path.join(FOLDER, 'PostToCNCjs.manifest'), encoding='utf-8') as file:
            manifest = json.load(file)
        problems += [f'The manifest has no {key}.' for key in ('type', 'id', 'version') if not manifest.get(key)]
    except (OSError, ValueError) as error:
        problems.append(f'The manifest cannot be read: {error}')

    for name in sorted(os.listdir(FOLDER)):
        if name.endswith('.py'):
            with open(os.path.join(FOLDER, name), encoding='utf-8') as file:
                try:
                    ast.parse(file.read(), name)
                except SyntaxError as error:
                    problems.append(f'{name}: {error}')

    for button in ('post', 'settings'):
        for size in (16, 32, 64):
            name = f'resources/{button}/{size}x{size}.png'
            try:
                with open(os.path.join(FOLDER, name), 'rb') as file:
                    header = file.read(24)
                if header[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', header[16:24]) != (size, size):
                    problems.append(f'{name} is not a PNG file with {size} x {size} pixels.')
            except OSError:
                problems.append(f'{name} is missing.')
    return problems


if __name__ == '__main__':
    found = find_problems()
    print('\n'.join(found) or 'The add-in folder is complete.')
    sys.exit(1 if found else 0)

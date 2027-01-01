"""The settings of the add-in, stored for the current user of this computer."""

import json
import os
import sys
from dataclasses import asdict, dataclass, fields


@dataclass
class Settings:
    server: str = ''
    user_name: str = ''
    post_location: str = ''  # "fusion" or "local", see posting.py
    post_file: str = ''


# Not stored on disk. It is asked for again after Fusion was closed.
session_password = ''


def settings_path():
    """
    @brief Finds the settings file. It is outside the add-in, so an update does not delete it.
    @return the path of the file
    """
    if sys.platform == 'darwin':
        folder = os.path.expanduser('~/Library/Application Support')
    else:
        folder = os.environ.get('APPDATA') or os.path.expanduser('~/.config')
    return os.path.join(folder, 'cncjs-fusion', 'settings.json')


def load_settings():
    """
    @brief Reads the settings.
    @return the settings, with defaults for everything that is missing
    """
    try:
        with open(settings_path(), encoding='utf-8') as file:
            stored = json.load(file)
    except (OSError, ValueError):
        return Settings()
    if not isinstance(stored, dict):
        return Settings()
    return Settings(**{field.name: stored[field.name] for field in fields(Settings)
                       if isinstance(stored.get(field.name), str)})


def save_settings(settings):
    """
    @brief Writes the settings.
    @param settings - the settings to store
    """
    os.makedirs(os.path.dirname(settings_path()), exist_ok=True)
    with open(settings_path(), 'w', encoding='utf-8') as file:
        json.dump(asdict(settings), file, indent=2)

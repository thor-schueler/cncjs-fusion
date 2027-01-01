"""Posts single operations with Fusion and waits for the complete NC file."""

import os
import re
import time
from dataclasses import dataclass

import adsk.cam
import adsk.core

TIMEOUT_POST = 120
STABLE_TIME = 0.6  # a file counts as complete when its size has not changed for this time,
STABLE_TIME_AT_END = 0.1  # or for this time if it has a program end
POLL_TIME = 0.05


class PostingError(Exception):
    """A problem that is described for the user."""


@dataclass
class Post:
    """A post processor file."""

    location: str  # "fusion" for the posts of Fusion, "local" for the posts of the user
    file: str
    path: str

    @property
    def label(self):
        return f'{self.file} ({"Fusion library" if self.location == "fusion" else "My posts"})'


def list_posts(cam):
    """
    @brief Lists the posts on this computer, without those that upload to cncjs themselves.
    @param cam - the CAM product of the document
    @return the posts, those of the user first
    """
    posts = []
    # The folder of Fusion changes with every update, so settings refer to the location by its name.
    for location, folder in (('local', cam.personalPostFolder), ('fusion', cam.genericPostFolder)):
        if not folder or not os.path.isdir(folder):
            continue
        for file in sorted(os.listdir(folder), key=str.lower):
            path = os.path.join(folder, file)
            if file.lower().endswith('.cps') and not (location == 'local' and 'CNCJS UPLOAD' in read_text(path)):
                posts.append(Post(location, file, path))
    return posts


def find_post(posts, location, file):
    """
    @brief Finds the post of the settings. Without a setting, this is the Grbl post.
    @param posts - the result of list_posts
    @param location - the location from the settings, or an empty string
    @param file - the file name from the settings, or an empty string
    @return the post, or None
    """
    if file:
        return next((post for post in posts if (post.location, post.file) == (location, file)), None)
    return next((post for post in posts if post.file.lower() == 'grbl.cps'), None)


def read_extension(post):
    """
    @brief Reads the extension of the NC files from a post.
    @param post - the post
    @return the extension with its dot
    """
    match = re.search(r'^\s*extension\s*=\s*["\'](\w+)["\']', read_text(post.path), re.MULTILINE)
    return f'.{match.group(1)}' if match else '.nc'


def post_operation(cam, operation, post, program_number, comment, folder):
    """
    @brief Posts one operation and waits until the NC file is complete.
    @param cam - the CAM product of the document
    @param operation - the operation
    @param post - the post
    @param program_number - the name of the program. Some posts only accept numbers, and a name with
      special characters makes Fusion fail.
    @param comment - the comment of the program
    @param folder - a new, empty folder, so that an older file cannot be taken for the result
    @return the path of the NC file
    """
    post_input = adsk.cam.PostProcessInput.create(
        str(program_number),
        post.path.replace('\\', '/'),
        folder.replace('\\', '/'),
        adsk.cam.PostOutputUnitOptions.DocumentUnitsOutput)
    post_input.isOpenInEditor = False
    post_input.programComment = comment
    if not cam.postProcess(operation, post_input):
        raise PostingError(describe_failure(folder))

    path = wait_for_program(folder)
    # A program that stops early is dangerous, so the end is checked where it is known.
    if post.file.lower().startswith('grbl') and not has_program_end(read_text(path)):
        raise PostingError('The NC file has no program end (M30). It may be incomplete.')
    return path


def wait_for_program(folder):
    """
    @brief Waits until Fusion has written the NC file. It may appear after the call has returned.
    @param folder - the folder that only holds the files of this program
    @return the path of the NC file
    """
    end = time.monotonic() + TIMEOUT_POST
    last_state = None
    stable_since = 0.0
    while time.monotonic() < end:
        names = os.listdir(folder)
        if any(name.lower().endswith('.failed') for name in names):
            raise PostingError(describe_failure(folder))
        programs = [name for name in names if not name.lower().endswith('.log')]
        state = [(name, os.path.getsize(os.path.join(folder, name))) for name in sorted(programs)]
        now = time.monotonic()
        if state != last_state:
            last_state, stable_since = state, now
        elif state and all(size for _, size in state) and now - stable_since >= STABLE_TIME_AT_END:
            path = os.path.join(folder, state[0][0])
            is_stable = now - stable_since >= STABLE_TIME
            if len(state) > 1 and is_stable:
                raise PostingError('The post wrote several files. Posts that split a program are not supported.')
            if len(state) == 1 and (is_stable or has_program_end(read_text(path))):
                return path
        adsk.doEvents()
        time.sleep(POLL_TIME)
    raise PostingError(describe_failure(folder))


def has_program_end(gcode):
    """
    @brief Checks whether a program ends with M30, M2 or %.
    @param gcode - the G-code
    @return True if it does
    """
    lines = [line.strip() for line in gcode.splitlines() if line.strip()]
    # Some programs also start with %, so a single line is not an end.
    return len(lines) > 1 and re.fullmatch(r'%|(N\d+\s*)?M(30|0?2)\b.*', lines[-1], re.IGNORECASE) is not None


def describe_failure(folder):
    """
    @brief Looks for the reason in the log of the post.
    @param folder - the folder of the program
    @return a description for the user
    """
    for name in os.listdir(folder):
        if name.lower().endswith(('.log', '.failed')):
            match = re.search(r'^\s*Error:\s*(.+)$', read_text(os.path.join(folder, name)), re.MULTILINE)
            if match:
                return f'Fusion could not post the operation: {match.group(1).strip()}'
    return 'Fusion did not create an NC file.'


def read_text(path):
    """
    @brief Reads a text file. Unknown characters do not matter for the checks here.
    @param path - the path of the file
    @return the text
    """
    with open(path, encoding='utf-8', errors='replace') as file:
        return file.read()

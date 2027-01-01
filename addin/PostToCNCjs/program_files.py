"""Names and paths of the programs in the cncjs watch directory. Does not need Fusion."""

import re
from dataclasses import dataclass


@dataclass
class ProgramFile:
    """The place of one operation in the watch directory."""

    folder: str  # <document>/<setup>
    stem: str  # <number> <operation>, without the extension

    def path(self, extension):
        """
        @brief Builds the path of the file.
        @param extension - the extension with its dot, e.g. ".nc"
        @return the path relative to the watch directory
        """
        return f'{self.folder}/{self.stem}{extension}'


def clean_name(name, fallback):
    """
    @brief Turns a name from Fusion into a name for one file or folder, like post/cncjs-upload.cps.
    @param name - the name of a document, setup or operation
    @param fallback - the result if nothing is left of the name
    @return the name without characters that are not allowed in a file name
    """
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name)[:80]
    return cleaned.strip('. \t') or fallback  # a leading dot would hide the file


def document_folder(document_name):
    """
    @brief Names the folder of a document. Without the version, every version uses the same folder.
    @param document_name - the name that Fusion shows, e.g. "Bracket v12"
    @return the name of the folder
    """
    return clean_name(re.sub(r' v\d+$', '', document_name), 'Untitled')


def plan_files(document_name, setups):
    """
    @brief Assigns a file to every operation. The number is the position in the setup, so an operation
      has the same number whether it is posted alone or with others.
    @param document_name - the name that Fusion shows
    @param setups - a list of (setup name, [operation names]) in the order of the browser
    @return a list with one list of ProgramFile for each setup
    """
    root = document_folder(document_name)
    used = set()
    plan = []
    for setup_name, operation_names in setups:
        cleaned = clean_name(setup_name, 'Setup')
        folder = cleaned
        suffix = 2
        while folder.lower() in used:  # e.g. "A/B" and "A:B"
            folder = f'{cleaned} ({suffix})'
            suffix += 1
        used.add(folder.lower())
        digits = max(2, len(str(len(operation_names))))
        plan.append([
            ProgramFile(f'{root}/{folder}', f'{number:0{digits}} {clean_name(name, "program")}')
            for number, name in enumerate(operation_names, 1)
        ])
    return plan


def find_unmatched(files, planned):
    """
    @brief Finds files that do not belong to an operation, e.g. after it was renamed or deleted.
    @param files - the names of the files in the folder of a setup
    @param planned - the ProgramFile objects of this setup
    @return the names of the files without an operation
    """
    stems = {item.stem for item in planned}
    return [name for name in files if name.rpartition('.')[0] not in stems]

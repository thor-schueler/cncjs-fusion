# cncjs-fusion

Brings programs from Autodesk Fusion straight into the watch directory of [cncjs](https://github.com/cncjs/cncjs), sorted by document and setup. You post in Fusion and load the program in cncjs, without copying files.

There are two ways to do this. They work independently, so you only need one.

- **[Add-in](addin/README.md):** a button in Fusion that posts a single operation, a setup or the whole document.
- **[Post](post/README.md):** a version of Autodesk's Grbl post that uploads every program you post with Fusion's own dialog.

## Which one fits?

| | Add-in | Post |
| --- | --- | --- |
| **Posting** | Own button and dialog | Fusion's post dialog |
| **Posts in one go** | One or more operations, setups, or the whole document | One program at a time |
| **Files in cncjs** | `<document>/<setup>/01 Rough Cut.nc`, numbered in running order | `<document>/<setup>/Rough Cut.nc` |
| **Before posting, you see** | Which files are new, replaced or no longer match an operation | – |
| **Existing files** | Replaced, marked in the list | Replaced, or posting fails if you choose so |
| **Post processor** | Any post on your computer, unchanged | Autodesk's Grbl post |
| **Settings of the post** | Defaults of the post | Can be changed in the dialog for each program |
| **Local file** | Temporary, deleted automatically | In the output folder, can be deleted automatically on Windows |
| **Password** (only with user accounts) | Kept until Fusion is closed | Stored as readable text with the post settings |
| **Installation** | `./make.sh deploy` | `./make.sh deploy post` |
| **Status** | In development | Works in Fusion on Windows |

**In short:** use the add-in if you post several operations or whole setups. Use the post if you want to stay in Fusion's dialog and change the settings of the post there.

If you use both, a program can exist twice in cncjs: once with a number from the add-in and once without from the post.

## Requirements

Both need a cncjs server that can manage folders in its watch directory, started with a watch directory. This is **not part of a cncjs release yet**. It is in the branch [feat/watch-folder-api](https://github.com/thor-schueler/cncjs/tree/feat/watch-folder-api). With an unsuitable server, both show a message and upload nothing.

## Common to both

- The folder of a document has no version, so `Bracket v12` and `Bracket v13` use the same folder.
- Characters that are not allowed in file names become `_`.
- cncjs does not load a program automatically. A program that is already loaded stays the old one until you load it again.
- With a personal Fusion license, programs cannot contain tool changes. Post each operation to its own file, and change the tool between the files.

## Building and testing

`make.sh` runs in Git Bash, in WSL and on macOS:

| Command | What it does |
| --- | --- |
| `./make.sh test` | Tests the add-in |
| `./make.sh test post` | Tests the post |
| `./make.sh deploy` | Tests the add-in and installs it in Fusion |
| `./make.sh deploy post` | Tests, builds and installs the post |

If a test fails, nothing is installed.

## License

The code in this repository is under the [MIT license](LICENSE). Autodesk's Grbl post is under Autodesk's copyright and is not part of this repository.

The icons of the add-in are based on the icon of [cncjs](https://github.com/cncjs/cncjs), Copyright (c) 2015-2017 Cheton Wu, which is under the [MIT license](https://github.com/cncjs/cncjs/blob/master/LICENSE).

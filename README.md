# cncjs-fusion-post

Posts from Autodesk Fusion straight into the watch directory of [cncjs](https://github.com/cncjs/cncjs):

```
<document>/<setup>/<operation>.nc
```

`cncjs-upload.cps` is a block that is appended to a copy of a milling post, such as Autodesk's Grbl post. It adds a **CNCjs** group to the post settings and uploads the file after posting. The G-code is not changed.

## Requirements

- A cncjs server whose `GET /api/watch/status` answers with `supportsFolders: true` (branch `feat/watch-folder-api`), started with a watch directory.
- With HTTPS: the computer that runs Fusion trusts the certificate of the server.

## Installation

1. Download `grbl.cps` from the [Autodesk post library](https://cam.autodesk.com/hsmposts?p=grbl).
2. Append the block:

   ```sh
   cat grbl.cps cncjs-upload.cps > grbl-cncjs.cps
   ```

3. In Fusion, open **Manage > Post Library** in the Manufacture workspace and import `grbl-cncjs.cps` into the local library.
4. Post an operation with **Grbl (CNCjs upload)** and enter the server address in the **CNCjs** group.

The combined file contains Autodesk's post, which is under Autodesk's copyright. Do not publish it; share the block instead.

## Behavior

- The version is removed from the document name, so `Bracket v12` and `Bracket v13` use the same folder.
- Characters that are not allowed in file names become `_`.
- A program with several operations is named like the NC file. A program with several setups is placed in the document folder.
- An existing file is replaced, unless **Replace existing file** is disabled.
- If the upload fails, posting fails with a message.
- cncjs does not load the file. A program that is already loaded stays the old one until it is loaded again.
- **Split file** is not supported.
- The password is stored as readable text with the post settings. If cncjs has user accounts, use a separate one for posting.

## Tests

```sh
node test/run.js <server> <watch directory> [user password]
```

The tests run the block with stand-ins for Fusion's engine against a real cncjs server. They write to the watch directory, so use an empty one..

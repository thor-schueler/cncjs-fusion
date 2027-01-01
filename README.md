# cncjs-fusion

Posts from Autodesk Fusion straight into the watch directory of [cncjs](https://github.com/cncjs/cncjs):

```
<document>/<setup>/<operation>.nc
```

`post/cncjs-upload.cps` is a block that is appended to Autodesk's Grbl post. It adds a **CNCjs** group to the post settings and uploads the file after posting. The G-code is not changed.

## Requirements

- A cncjs server whose `GET /api/watch/status` answers with `supportsFolders: true`, started with a watch directory. This is not part of a cncjs release yet.
- With HTTPS: the computer that runs Fusion trusts the certificate of the server.
- For the build: Bash and curl, e.g. in WSL.

## Installation

1. Build the post:

   ```sh
   post/build.sh
   ```

   This downloads Autodesk's Grbl post and creates `build/grbl-cncjs.cps`. Git ignores the `build` folder. If the download fails, get the post from the [Autodesk post library](https://cam.autodesk.com/hsmposts?p=grbl) and run `post/build.sh <file>`.

2. Copy `build/grbl-cncjs.cps` to Fusion's local posts:

   - Windows: `%APPDATA%\Autodesk\Fusion 360 CAM\Posts`
   - macOS: `~/Library/Application Support/Autodesk/Fusion 360 CAM/Posts`

3. Post an operation with **Grbl (CNCjs upload)** and enter the server address in the **CNCjs** group.

Autodesk's post is under Autodesk's copyright and is not part of this repository. Do not publish the combined file.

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
node post/test/run.js <server> <watch directory> [user password]
```

The tests run the block with stand-ins for Fusion's engine against a real cncjs server. They write to the watch directory, so use an empty one.

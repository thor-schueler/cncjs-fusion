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

2. In Fusion, open the **Manufacture** workspace and go to **Manage > Post Library**. Select **My posts > Local**, click **Import** and choose `build/grbl-cncjs.cps`.

3. Select the post and open the **Info** tab on the right:

   ![The post in Fusion's Post Library](docs/post-library.png)

   - **Description** in the list is **Grbl (CNCjs upload)**.
   - **Version** on the **Info** tab is the version of this post, explained under [Versions](#versions). The description names the version of Autodesk's post that it is based on.
   - **Run without restrictions** should already be enabled. Leave it on: the upload was only tested with this setting. According to Autodesk's reference, network access requires security level 0.

4. Post an operation with **Grbl (CNCjs upload)** and enter the server address in the **CNCjs** group.

### Updating the post

The Post Library can import a new post, but it cannot replace an existing one. Use one of these ways:

- **Replace the file** in Fusion's folder for local posts with the new `build/grbl-cncjs.cps`:
  - Windows: `%APPDATA%\Autodesk\Fusion 360 CAM\Posts`
  - macOS: `~/Library/Application Support/Autodesk/Fusion 360 CAM/Posts`
- **Delete the post** in the Post Library and import it again.

Then check the version on the **Info** tab.

### Versions

A version such as `1.2.3` consists of:

- **Major and minor** (`1.2`), set by hand at the top of `post/cncjs-upload.cps`.
- **Patch** (`3`), set by the build: the number of commits that changed `post/cncjs-upload.cps` since major and minor were set. It starts at 1 with the commit that sets them.

Fusion only accepts a whole number, so the **Version** field shows two digits each, without the leading zero:

| Version | In Fusion |
| --- | --- |
| 1.0.1 | 10001 |
| 1.2.3 | 10203 |
| 12.0.1 | 120001 |

The description on the **Info** tab shows the normal version and the version of Autodesk's post. **Test build** means that the post was built with changes that are not committed, or without the complete Git history, e.g. from a ZIP download. The post log shows the version too.

Autodesk's post is under Autodesk's copyright and is not part of this repository. Do not publish the combined file.

## Behavior

- The version is removed from the document name, so `Bracket v12` and `Bracket v13` use the same folder.
- Characters that are not allowed in file names become `_`.
- A program with several operations is named like the NC file. A program with several setups is placed in the document folder.
- An existing file is replaced, unless **Replace existing file** is disabled.
- Fusion always writes a local file first. **Delete local file after upload** deletes it about 10 seconds after cncjs has confirmed the upload, because Fusion reports an error if the file is missing when the post ends. It is disabled by default and only works on Windows. Disable **Open NC file in editor** when you use it.
- If the upload fails, posting fails with a message.
- cncjs does not load the file. A program that is already loaded stays the old one until it is loaded again.
- **Split file** is not supported.
- The password is stored as readable text with the post settings. If cncjs has user accounts, use a separate one for posting.

## Tests

```sh
node post/test/run.js <server> <watch directory> [user password]
```

The tests run the block with stand-ins for Fusion's engine against a real cncjs server. They write to the watch directory, so use an empty one.

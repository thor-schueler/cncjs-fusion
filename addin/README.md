# Post to CNCjs, an add-in for Autodesk Fusion

Posts operations straight into the watch directory of cncjs, one file for each operation:

```
<document>/<setup>/<number> <operation>.nc
```

To post with Fusion's own dialog instead, see the [post](../post/README.md). The [overview](../README.md) compares both.

The number is the position of the operation in its setup, so the files are listed in the order in which they run. An operation has the same number whether it is posted alone or with others.

## Requirements

- A cncjs server with folder support in the watch directory, see the [overview](../README.md#requirements).
- A post on this computer: one under **My posts > Local** in the Post Library, or one that Fusion has installed. Posts that contain `cncjs-upload.cps` are not offered, because they upload the program themselves.
- With HTTPS: the operating system trusts the certificate. Certificates from Caddy's `tls internal` work if its root certificate is installed.

## Installation

1. Copy the folder `PostToCNCjs` to Fusion's folder for add-ins. In PowerShell, from the root of the repository:

   ```powershell
   Copy-Item -Recurse -Force addin\PostToCNCjs "$env:APPDATA\Autodesk\Autodesk Fusion 360\API\AddIns\"
   ```

   On macOS, the folder is `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns`.

2. In Fusion, press **Shift+S** to open **Scripts and Add-Ins**, select **PostToCNCjs** and run it. It starts by itself the next time.

3. In the **Manufacture** workspace, open **Actions > CNCjs Settings**, enter the server address, choose the post and click **Save**. The message shows whether the connection works.

To update the add-in, stop it in **Scripts and Add-Ins**, copy the folder again and run it.

## Posting

Click **Actions > Post to CNCjs**. What you have selected in the browser decides what is ticked:

| Selected | Ticked |
| --- | --- |
| Operations | these operations |
| A setup, folder or pattern | everything in it |
| Nothing | everything |

**Status** shows what happens with each operation:

| Status | Meaning |
| --- | --- |
| New | The file does not exist in cncjs. |
| Replaces | The file exists in cncjs and is replaced. |
| Outdated toolpath, No toolpath, Generating, Suppressed | The operation cannot be posted. Generate the toolpath in Fusion first. |

**Without operation** lists files in cncjs that do not match an operation, e.g. after it was renamed, moved or deleted, or files from the [post](../post/README.md), which have no number. They are not changed.

If an operation fails, the others are still posted. A message at the end shows what was uploaded.

## Good to know

- **The add-in uses the default settings of the post**, not the ones that you last chose in Fusion's own post dialog. To use other settings, change the defaults in your copy of the post.
- The password is only kept until Fusion is closed. The other settings are stored in `%APPDATA%\cncjs-fusion\settings.json`.
- With a Grbl post, a program without an end (`M30`) is not uploaded, because it may be incomplete.
- Inserting, moving or deleting an operation changes the numbers of those after it. Their old files are then listed under **Without operation**.

## Tests

```sh
python addin/test/test_addin.py <server> <watch directory> [user password]
```

The tests need Python 3.10 or later. They run the add-in with a stand-in for Fusion against a real cncjs server. They write to the watch directory and **empty it first**, so use one that is only for tests.

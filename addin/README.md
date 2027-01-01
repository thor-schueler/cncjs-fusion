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

1. Test and install the add-in, from the root of the repository. This works in Git Bash, in WSL and on macOS, and needs Python 3.10 or later. On Windows, it uses the Python of Fusion if it finds it.

   ```sh
   ./make.sh deploy
   ```

   To install it by hand instead, copy the folder `addin/PostToCNCjs` to `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns`, on macOS to `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns`.

2. In Fusion, press **Shift+S** to open **Scripts and Add-Ins**. Switch on **Run** for **PostToCNCjs**. With **Run on Startup**, it starts together with Fusion.

   ![PostToCNCjs in Scripts and Add-Ins](../docs/addin-activate-dialog.png)

3. In the **Manufacture** workspace, click **Actions > Post to CNCjs**. The first time, the **Settings** at the bottom of the dialog are open: enter the server address and click **Connect**.

   ![The button in the Actions panel](../docs/addin-icon.png)

To update the add-in, run `./make.sh deploy` again. Then switch **Run** off and on again in **Scripts and Add-Ins**, because Fusion uses the old version until then. The settings are kept.

## Posting

Click **Actions > Post to CNCjs**. What you have selected in the browser decides what is ticked:

| Selected | Ticked |
| --- | --- |
| Operations | these operations |
| A setup, folder or pattern | everything in it |
| Nothing | everything |

![The dialog with the operations of a setup](../docs/addin-post.png)

The last column shows what happens with each operation:

| Status | Meaning |
| --- | --- |
| New | The file does not exist in cncjs. |
| Replaces | The file exists in cncjs and is replaced. |
| Outdated toolpath, No toolpath, Generating, Suppressed | The operation cannot be posted. Generate the toolpath in Fusion first. |

**Without operation** lists files in cncjs that do not match an operation, e.g. after it was renamed, moved or deleted, or files from the [post](../post/README.md), which have no number. They are not changed.

If an operation fails, the others are still posted. A message at the end shows what was uploaded:

![The message after posting](../docs/addin-post-confirm.png)

In cncjs, the programs are then in the watch directory, in the folder of the setup:

![The programs in the watch directory of cncjs](../docs/addin-cncjs-watch.png)

## Settings

The **Settings** section at the bottom of the dialog is closed while everything works. It opens by itself if there is no connection or the post is missing.

| Setting | Meaning |
| --- | --- |
| Server address | The address that you open cncjs with, e.g. `https://cnc-pi.local` or `http://cnc-pi.local:8000` |
| User name, Password | Only needed if cncjs has user accounts |
| Connect | Connects to cncjs and saves the settings above. After a change, posting is only possible when the connection works. |
| Post | The post processor. It is saved when you post. |

## Good to know

- **The add-in uses the default settings of the post**, not the ones that you last chose in Fusion's own post dialog. To use other settings, change the defaults in your copy of the post.
- The password is only kept until Fusion is closed. The other settings are stored in `%APPDATA%\cncjs-fusion\settings.json`.
- With a Grbl post, a program without an end (`M30`) is not uploaded, because it may be incomplete.
- Inserting, moving or deleting an operation changes the numbers of those after it. Their old files are then listed under **Without operation**.

## Tests

```sh
./make.sh test
```

The tests run the add-in with stand-ins for Fusion and cncjs, without and with user accounts. To test with a real cncjs server, give its address and its watch directory, which must be empty:

```sh
./make.sh test addin http://localhost:8000 /tmp/watch [user password]
```

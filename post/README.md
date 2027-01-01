# Grbl post with upload to cncjs

A Grbl post for Autodesk Fusion that uploads every program to the watch directory of cncjs after posting:

```
<document>/<setup>/<operation>.nc
```

`cncjs-upload.cps` is a block that is appended to Autodesk's Grbl post. It adds a **CNCjs** group to the post settings. The G-code is not changed.

To post several operations or whole setups in one go, see the [add-in](../addin/README.md). The [overview](../README.md) compares both.

## Requirements

- A cncjs server with folder support in the watch directory, see the [overview](../README.md#requirements).
- With HTTPS: Windows trusts the certificate of the server. See [HTTPS](#https) for certificates from Caddy.
- For the build: Bash and curl, e.g. in WSL.

## Installation

1. Build the post, from the root of the repository:

   ```sh
   post/build.sh
   ```

   This downloads Autodesk's Grbl post and creates `build/grbl-cncjs.cps`. Git ignores the `build` folder. Do not publish this file, because it contains Autodesk's post. If the download fails, get the post from the [Autodesk post library](https://cam.autodesk.com/hsmposts?p=grbl) and run `post/build.sh <file>`.

2. In Fusion, open the **Manufacture** workspace and go to **Manage > Post Library**. Select **My posts > Local**, click **Import** and choose `build/grbl-cncjs.cps`.

3. Select the post and open the **Info** tab on the right:

   ![The post in Fusion's Post Library](../docs/post-library.png)

   - **Description** in the list is **Grbl (CNCjs upload)**.
   - **Version** on the **Info** tab is the version of this post, explained under [Versions](#versions). The description names the version of Autodesk's post that it is based on.
   - **Run without restrictions** should already be enabled. Leave it on: the upload was only tested with this setting. According to Autodesk's reference, network access requires security level 0.

## Posting an operation

1. In the **Manufacture** workspace, right-click an operation and choose **Post Process**. If the toolpath is out of date, generate it first.

   ![The post dialog with the CNCjs settings](../docs/post-operation.png)

2. Select **Grbl (CNCjs upload)** as the **Post**.

3. Check the settings in the **CNCjs** group:

   | Setting | Default | Meaning |
   | --- | --- | --- |
   | Upload to CNCjs | on | Uploads the program after posting. If it is off, the post works like Autodesk's. |
   | Server address | empty | The address that you open cncjs with, e.g. `https://cnc-pi.local` or `http://cnc-pi.local:8000`. See also [HTTPS](#https). |
   | Replace existing file | on | If it is off, posting fails when the file already exists in cncjs. |
   | Delete local file after upload | off | Deletes the file in the output folder about 10 seconds after the upload. Only on Windows. |
   | User name, Password | empty | Only needed if cncjs has user accounts. The password is stored as readable text with the post settings. |

4. In the **Program** section, only these settings matter for the upload:

   - **File name** is only used in cncjs if you post several operations together. A single operation is named like the operation in Fusion.
   - **Output folder** is where Fusion writes the local file. Any folder works.
   - **Open NC file in editor** must be off if the local file is deleted.

5. Click **Post**. The program is now in the watch directory of cncjs:

   ```
   <document>/<setup>/<operation>.nc
   ```

6. Load the program in cncjs. This is not done automatically, and a program that is already loaded stays the old one until you load it again.

If posting fails, the program may not be in cncjs, or may be an older version. The message and the post log show the reason.

## HTTPS

HTTPS works with public certificates and, on Windows, with certificates from your own authority, such as Caddy's `tls internal`. In the second case, the root certificate of the authority must be installed in Windows under **Trusted Root Certification Authorities**. If a browser such as Edge opens cncjs without a warning, it is.

**Why the post uses `curl.exe`:** The network library in Fusion's post engine checks whether a certificate has been revoked, and refuses certificates that do not say where to check this. Caddy's internal certificates do not. Browsers accept them, so cncjs opens there although the post cannot connect.

If the post engine cannot connect to an HTTPS address, the post sends the request again with `curl.exe`, which is part of Windows 10 and later:

- It uses the option `--ssl-revoke-best-effort`, which accepts *missing* revocation information. Certificates that Windows does not trust, or that are known to be revoked, are still refused.
- The program and the sign-in are passed in temporary files, not on the command line. The files are deleted after each request.
- The post log shows `The post engine could not connect … Trying curl.exe.` This is normal with such a certificate.

If the connection still fails, run this in PowerShell with your address:

```powershell
curl.exe -sS --ssl-revoke-best-effort -o NUL -w "%{http_code}\n" https://cnc-pi.local/api/watch/status
```

`403` is the good result: the connection works, and only the sign-in is missing. A certificate error means that Windows does not trust the root certificate.

On macOS, the post only uses the post engine. Use HTTP in the local network if it cannot connect.

## Updating the post

The Post Library can import a new post, but it cannot replace an existing one. Use one of these ways:

- **Run `./make.sh deploy post`** from the root of the repository. It tests and builds the post and replaces the file in Fusion. The tests need Node.js, Python, curl and OpenSSL.
- **Replace the file by hand** in Fusion's folder for local posts with the new `build/grbl-cncjs.cps`:
  - Windows: `%APPDATA%\Autodesk\Fusion 360 CAM\Posts`
  - macOS: `~/Library/Application Support/Autodesk/Fusion 360 CAM/Posts`
- **Delete the post** in the Post Library and import it again.

Then check the version on the **Info** tab.

## Versions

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

## Behavior

- A program with several operations is named like the NC file. A program with several setups is placed in the document folder.
- An existing file is replaced, unless **Replace existing file** is disabled.
- Fusion always writes a local file first. **Delete local file after upload** deletes it about 10 seconds after cncjs has confirmed the upload, because Fusion reports an error if the file is missing when the post ends. It is disabled by default and only works on Windows. Disable **Open NC file in editor** when you use it.
- If the upload fails, posting fails with a message.
- **Split file** is not supported.

## Tests

```sh
./make.sh test post
```

The tests need Node.js, Python, curl and OpenSSL. They run the block with stand-ins for Fusion's engine and cncjs, without and with user accounts. To test with a real cncjs server, give its address and its watch directory, which must be empty:

```sh
./make.sh test post http://localhost:8000 /tmp/watch [user password]
```

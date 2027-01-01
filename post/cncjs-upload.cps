
// >>>>> CNCJS UPLOAD
// Uploads the posted program to the watch directory of cncjs as
// <document>/<setup>/<operation>.<extension>.
//
// Append this file to the end of a copy of a Fusion milling post, e.g. Autodesk's Grbl post.
// It does not change the G-code. It needs a cncjs server that can manage folders in the watch
// directory (GET /api/watch/status answers with supportsFolders: true).

// The version of this post as major.minor, each from 0 to 99. Set by hand.
var cncjsPostVersion = "1.1";
// Set by post/build.sh. The patch is the number of commits of this file since major.minor was set.
var cncjsPostPatch = 0;
var isCncjsTestBuild = true;
var cncjsBasePost = "an unknown post";

/**
 * @brief Describes the version of this post for the user.
 * @return the version, e.g. "1.0.1" or "1.0.1 test build"
 */
function getCncjsPostVersionText() {
  return cncjsPostVersion + "." + cncjsPostPatch + (isCncjsTestBuild ? " test build" : "");
}

// Fusion shows the long description on the Info tab of the Post Library.
description = description + " (CNCjs upload)";
longDescription = "Posts straight into the cncjs watch directory, sorted by document, setup and operation. " +
  "Based on Autodesk's " + cncjsBasePost + ". " +
  "Version " + getCncjsPostVersionText() + ".";

// A post with this capability can also be run for a machine simulation, which must not upload.
if (typeof CAPABILITY_MACHINE_SIMULATION !== "undefined") {
  capabilities = capabilities & ~CAPABILITY_MACHINE_SIMULATION;
}

if (typeof groupDefinitions === "undefined") {
  groupDefinitions = {};
}
groupDefinitions.cncjs = {
  title      : "CNCjs",
  description: "Upload to the watch directory of cncjs",
  collapsed  : false,
  order      : 0
};

properties.cncjsUpload = {
  title      : "Upload to CNCjs",
  description: "Uploads the program as <document>/<setup>/<operation> after posting.",
  group      : "cncjs",
  type       : "boolean",
  value      : true,
  scope      : "post",
  order      : 1
};
properties.cncjsServer = {
  title      : "Server address",
  description: "Address of cncjs, e.g. https://cnc-pi.local or http://cnc-pi.local:8000",
  group      : "cncjs",
  type       : "string",
  value      : "",
  scope      : "post",
  order      : 2
};
properties.cncjsReplaceFile = {
  title      : "Replace existing file",
  description: "If disabled, posting fails when the file already exists in the watch directory.",
  group      : "cncjs",
  type       : "boolean",
  value      : true,
  scope      : "post",
  order      : 3
};
properties.cncjsDeleteLocalFile = {
  title      : "Delete local file after upload",
  description: "Deletes the NC file on this computer about 10 seconds after cncjs has confirmed the upload. Only on Windows. Disable 'Open NC file in editor' as well.",
  group      : "cncjs",
  type       : "boolean",
  value      : false,
  scope      : "post",
  order      : 4
};
properties.cncjsUserName = {
  title      : "User name",
  description: "Leave empty if cncjs has no user accounts.",
  group      : "cncjs",
  type       : "string",
  value      : "",
  scope      : "post",
  order      : 5
};
properties.cncjsPassword = {
  title      : "Password",
  description: "Stored as readable text with the post settings. Leave empty if cncjs has no user accounts.",
  group      : "cncjs",
  type       : "string",
  value      : "",
  scope      : "post",
  order      : 6
};

/**
 * @brief Turns a name from Fusion into a name for one file or folder.
 * @param name - the name of a document, setup or operation
 * @param fallback - the result if nothing is left of the name
 * @return the name without characters that are not allowed in a file name
 */
function toCncjsFileName(name, fallback) {
  var fileName = String(name)
    .replace(/[<>:"\/\\|?*\x00-\x1f]/g, "_")
    .substr(0, 80)
    .replace(/^[.\s]+|[.\s]+$/g, ""); // a leading dot would hide the file
  return fileName || fallback;
}

/**
 * @brief Reads a parameter from every section of the program.
 * @param parameterName - the name of the parameter, e.g. "operation-comment"
 * @return the different values, in the order of the program
 */
function getDistinctSectionValues(parameterName) {
  var values = [];
  for (var i = 0; i < getNumberOfSections(); ++i) {
    var section = getSection(i);
    var value = section.hasParameter(parameterName) ? String(section.getParameter(parameterName)) : "";
    if (value && values.indexOf(value) < 0) {
      values.push(value);
    }
  }
  return values;
}

/**
 * @brief Builds the path of the program in the watch directory.
 *   A program with several operations is named like the NC file, and one with several setups is
 *   placed directly in the document folder.
 * @return the path relative to the watch directory, separated by "/"
 */
function getCncjsFilePath() {
  var ncFileName = FileSystem.getFilename(getOutputPath());
  var dot = ncFileName.lastIndexOf(".");
  var programFileName = dot > 0 ? ncFileName.substr(0, dot) : ncFileName;
  var fileExtension = dot > 0 ? ncFileName.substr(dot) : "";

  // Fusion adds the version, e.g. "Bracket v12". Without it, every version uses the same folder.
  var documentName = String(getGlobalParameter("document-path", "")).replace(/ v\d+$/, "");
  var operationNames = getDistinctSectionValues("operation-comment");

  var path = [toCncjsFileName(documentName, "Untitled")];
  if (cncjsSetupNames.length === 1) {
    path.push(toCncjsFileName(cncjsSetupNames[0], "Setup"));
  } else if (cncjsSetupNames.length === 0) {
    warning("Fusion did not pass the name of the setup. The program is placed in the document folder of CNCjs.");
  }
  var name = operationNames.length === 1 ? operationNames[0] : programFileName;
  path.push(toCncjsFileName(name, "program") + fileExtension);
  return path.join("/");
}

/**
 * @brief Reads the posted NC file and checks that it was read completely.
 * @param path - the path of the NC file on this computer
 * @return the G-code
 */
function readPostedProgram(path) {
  var gcode = loadText(path, "utf-8");
  var expectedSize = FileSystem.getFileSize(path);
  var size = unescape(encodeURIComponent(gcode)).length;
  var lineCount = gcode.split("\n").length - 1;
  // The engine may convert CRLF to LF when it reads a file.
  if (!size || (size !== expectedSize && size + lineCount !== expectedSize)) {
    throw new Error("The NC file could not be read completely (" + size + " of " + expectedSize + " bytes).");
  }
  return gcode;
}

/**
 * @brief Converts an object to JSON that only contains ASCII characters, so that the result does not
 *   depend on how the engine encodes text.
 * @param value - the object
 * @return the JSON
 */
function toAsciiJson(value) {
  return JSON.stringify(value).replace(/[\u007f-\uffff]/g, function (character) {
    return "\\u" + ("0000" + character.charCodeAt(0).toString(16)).slice(-4);
  });
}

/**
 * @brief Sends a request with the HTTP client of the post engine.
 * @param method - the HTTP method. The engine only sends GET and POST reliably, so every other
 *   method is sent as POST with the X-HTTP-Method-Override header, which cncjs supports.
 * @param url - the complete address
 * @param token - the access token, or an empty string for signing in
 * @param json - the content to send, or an empty string
 * @return an object with the HTTP status and the text of the answer: { status, text }
 */
function sendWithEngine(method, url, token, json) {
  var request = new XMLHttpRequest();
  var isSentAsPost = method !== "GET" && method !== "POST";
  request.open(isSentAsPost ? "POST" : method, url, false, "", "");
  if (isSentAsPost) {
    request.setRequestHeader("X-HTTP-Method-Override", method);
  }
  request.setRequestHeader("Content-Type", "application/json");
  if (token) {
    request.setRequestHeader("Authorization", "Bearer " + token);
  }
  request.send(json || null);
  if (!Number(request.status)) {
    throw new Error("no answer");
  }
  return { status: Number(request.status), text: request.response };
}

/**
 * @brief Sends a request with curl.exe, which is part of Windows 10 and later.
 *   The HTTP client of the engine refuses certificates without revocation information, such as those
 *   of Caddy's internal authority. curl.exe can accept them with ssl-revoke-best-effort. It still
 *   refuses certificates that Windows does not trust and certificates that are known to be revoked.
 *   The content and the token are passed in temporary files, because other programs can read the
 *   command line.
 * @param method - the HTTP method
 * @param url - the complete address
 * @param token - the access token, or an empty string for signing in
 * @param json - the content to send, or an empty string
 * @return an object with the HTTP status and the text of the answer: { status, text }
 */
function sendWithCurl(method, url, token, json) {
  var folder = FileSystem.getTemporaryFolder();
  if (!FileSystem.isFolder(folder)) {
    FileSystem.makeFolder(folder);
  }
  var temporaryFile = FileSystem.getTemporaryFile("cncjs");
  folder = FileSystem.getFolderPath(temporaryFile);
  // Relative names, because curl.exe may not understand special characters in the path of the folder.
  var name = FileSystem.getFilename(temporaryFile);
  var files = { config: name + ".config", content: name + ".json", answer: name + ".answer", status: name + ".status" };

  function getPath(fileName) {
    return FileSystem.getCombinedPath(folder, fileName);
  }
  function quoteForConfig(value) {
    return "\"" + String(value).replace(/[\\"]/g, "\\$&") + "\"";
  }
  function writeFile(fileName, text) {
    var file = new TextFile(getPath(fileName), true, "ansi");
    file.write(text);
    file.close();
  }

  try {
    var config = [
      "url = " + quoteForConfig(url),
      "request = " + quoteForConfig(method),
      "header = \"Content-Type: application/json\"",
      "header = \"Expect:\"",
      "output = " + quoteForConfig(files.answer),
      "stderr = " + quoteForConfig(files.status),
      "write-out = \"%{stderr}%{http_code}\"",
      "silent",
      "show-error",
      "ssl-revoke-best-effort",
      "connect-timeout = 10",
      "max-time = 300"
    ];
    if (token) {
      config.push("header = " + quoteForConfig("Authorization: Bearer " + token));
    }
    if (json) {
      config.push("data-binary = " + quoteForConfig("@" + files.content));
      writeFile(files.content, json);
    }
    writeFile(files.config, config.join("\n") + "\n");

    var curl = "C:\\Windows\\System32\\curl.exe";
    execute(FileSystem.isFile(curl) ? curl : "curl.exe", "-q -K \"" + files.config + "\"", true, folder);

    if (!FileSystem.isFile(getPath(files.status))) {
      throw new Error("curl.exe could not be started");
    }
    // The file holds the status, after a message if the connection failed.
    var result = loadText(getPath(files.status), "utf-8").replace(/\s+$/, "");
    var status = Number(result.slice(-3));
    if (!status) {
      throw new Error(result.slice(0, -3).split("\n")[0].replace(/\s+$/, "") || "no answer");
    }
    return {
      status: status,
      text  : FileSystem.isFile(getPath(files.answer)) ? loadText(getPath(files.answer), "utf-8") : ""
    };
  } finally {
    [name, files.config, files.content, files.answer, files.status].forEach(function (fileName) {
      if (FileSystem.isFile(getPath(fileName))) {
        FileSystem.remove(getPath(fileName));
      }
    });
  }
}

/**
 * @brief Sends a request to the cncjs API. If the HTTP client of the engine cannot connect to an
 *   HTTPS address, the request is sent with curl.exe.
 * @param method - the HTTP method
 * @param url - the complete address
 * @param token - the access token, or an empty string for signing in
 * @param body - an object that is sent as JSON, or null
 * @return an object with the HTTP status and the answer: { status, data }
 */
function sendCncjsRequest(method, url, token, body) {
  var json = body ? toAsciiJson(body) : "";
  var answer;
  try {
    answer = sendWithEngine(method, url, token, json);
  } catch (e) {
    if (!/^https:/i.test(url) || getPlatform() !== "WIN32") {
      throw new Error("Could not connect to " + url + " (" + e.message + "). Check the server address and the network.");
    }
    log("The post engine could not connect (" + e.message + "). Trying curl.exe.");
    try {
      answer = sendWithCurl(method, url, token, json);
    } catch (curlError) {
      throw new Error("Could not connect to " + url + " (" + curlError.message + "). Check the server address, the network and the certificate.");
    }
  }

  var data = {};
  try {
    data = JSON.parse(answer.text) || {};
  } catch (e) {
    // An answer without JSON, e.g. from a proxy. The status describes the problem.
  }
  return { status: answer.status, data: data };
}

/**
 * @brief Uploads a program to the watch directory.
 * @param filePath - the path relative to the watch directory
 * @param gcode - the G-code
 */
function uploadToCncjs(filePath, gcode) {
  var server = String(getProperty("cncjsServer")).replace(/^\s+|[\s\/]+$/g, "");
  if (!/^https?:\/\/./i.test(server)) {
    throw new Error("Enter the server address in the CNCjs settings of the post, starting with http:// or https://.");
  }

  var signIn = sendCncjsRequest("POST", server + "/api/signin", "", {
    name    : String(getProperty("cncjsUserName")),
    password: String(getProperty("cncjsPassword"))
  });
  if (signIn.status === 401) {
    throw new Error("cncjs refused the user name or password.");
  }
  if (signIn.status !== 200 || !signIn.data.token) {
    throw new Error("Signing in failed with status " + signIn.status + ". Is this the address of cncjs?");
  }
  var token = signIn.data.token;

  var watch = sendCncjsRequest("GET", server + "/api/watch/status", token, null);
  if (watch.status !== 200) {
    throw new Error("Reading the watch directory status failed with status " + watch.status + ".");
  }
  if (!watch.data.configured) {
    throw new Error("cncjs has no watch directory configured.");
  }
  if (!watch.data.supportsFolders) {
    throw new Error("This version of cncjs cannot manage folders in the watch directory.");
  }

  var upload = sendCncjsRequest("PUT", server + "/api/watch/file", token, {
    file         : filePath,
    data         : gcode,
    createFolders: true,
    overwrite    : !!getProperty("cncjsReplaceFile")
  });
  if (upload.status !== 200) {
    throw new Error("Uploading " + filePath + " failed with status " + upload.status +
      (upload.data.msg ? ": " + upload.data.msg : "."));
  }
  // A POST without the override reads the file instead, and also answers with 200 if it exists.
  if (upload.data.file !== filePath || upload.data.data !== undefined) {
    throw new Error("cncjs did not confirm that " + filePath + " was written.");
  }
}

/**
 * @brief Deletes the NC file on this computer about 10 seconds after posting. Fusion reports an error
 *   if the file is missing when the post ends, so a separate PowerShell process deletes it later.
 *   A file that was posted again in the meantime is kept for the upload that is still running.
 * @param path - the path of the NC file on this computer
 */
function deleteLocalFileLater(path) {
  if (getPlatform() !== "WIN32") {
    warning("The local file was not deleted, because this is only supported on Windows: " + path);
    return;
  }
  // PowerShell also accepts typographic quotes as single quotes. A quote is escaped by doubling it.
  var quotedPath = "'" + path.replace(/['\u2018-\u201b]/g, "$&$&") + "'";
  var command = "$path = " + quotedPath + "; " +
    "Start-Sleep -Seconds 2; " +
    "$posted = (Get-Item -LiteralPath $path).LastWriteTimeUtc; " +
    "Start-Sleep -Seconds 8; " +
    "if ((Get-Item -LiteralPath $path).LastWriteTimeUtc -eq $posted) { Remove-Item -LiteralPath $path }";
  try {
    executeNoWait("powershell.exe", "-NoProfile -NonInteractive -WindowStyle Hidden -Command \"" + command + "\"", true, "");
    log("The local file will be deleted in about 10 seconds: " + path);
  } catch (e) {
    warning("The program was uploaded to CNCjs, but the local file could not be deleted: " + e);
  }
}

// The setup names arrive with onParameter, the sections are read in onClose, and the NC file is only
// complete in onTerminate.
var cncjsSetupNames = [];
var cncjsFilePath = "";
var onParameterOfPost = (typeof onParameter === "function") ? onParameter : null;
var onCloseOfPost = onClose;
var onTerminateOfPost = (typeof onTerminate === "function") ? onTerminate : null;

onParameter = function (name, value) {
  if (name === "job-description" && value && cncjsSetupNames.indexOf(String(value)) < 0) {
    cncjsSetupNames.push(String(value));
  }
  if (onParameterOfPost) {
    onParameterOfPost(name, value);
  }
};

onClose = function () {
  onCloseOfPost();
  if (!getProperty("cncjsUpload")) {
    return;
  }
  if (properties.splitFile && getProperty("splitFile") !== "none") {
    error("The CNCjs upload does not support split files. Set 'Split file' to 'No splitting'.");
    return;
  }
  cncjsFilePath = getCncjsFilePath();
};

onTerminate = function () {
  if (onTerminateOfPost) {
    onTerminateOfPost();
  }
  if (!cncjsFilePath) {
    return;
  }
  try {
    uploadToCncjs(cncjsFilePath, readPostedProgram(getOutputPath()));
    log("Uploaded to CNCjs: " + cncjsFilePath + " (post version " + getCncjsPostVersionText() + ")");
  } catch (e) {
    error("Not uploaded to CNCjs (post version " + getCncjsPostVersionText() + "). " + e.message);
    return;
  }
  if (getProperty("cncjsDeleteLocalFile")) {
    deleteLocalFileLater(getOutputPath());
  }
};
// <<<<< CNCJS UPLOAD

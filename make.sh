#!/usr/bin/env bash
#
# Tests the add-in and the post, and installs them in Fusion. Runs in Git Bash and WSL on Windows, and
# on macOS.
#
# Usage: ./make.sh test [addin|post]
#        ./make.sh test [addin|post] <server> <watch directory> [user password]
#        ./make.sh deploy [addin|post]
#
#   test    runs the tests, by default with a stand-in for cncjs. With a server, the watch directory
#           must be empty.
#   deploy  runs the tests and installs the result. It stops at the first problem and keeps the
#           installed version.
#
# Without addin or post, both commands use the add-in.
# FUSION_ADDINS and FUSION_POSTS replace the folders of Fusion.

# Started with "sh", e.g. dash on Ubuntu: continue with Bash, which the rest of this script needs.
if [ -z "${BASH_VERSION:-}" ]; then
  exec bash "$0" "$@"
fi

set -euo pipefail

readonly ADDIN="PostToCNCjs"
readonly POST="grbl-cncjs.cps"

# @brief Prints a message and ends the script.
# @param $1 - the message
fail() {
  echo "Error: $1" >&2
  exit 1
}

# @brief Prints the comment at the top of this file as help.
usage() {
  sed -n '3,/^$/s/^# \{0,1\}//p' make.sh
}

# @brief Finds a folder of the Windows user as a path for this shell.
# @param $1 - the name of the environment variable, APPDATA or LOCALAPPDATA
# @return the path, or nothing if this is not Windows
windows_folder() {
  local value
  if command -v cygpath > /dev/null; then # Git Bash
    cygpath -u "${!1}"
  elif command -v wslpath > /dev/null; then # WSL does not have the variables of Windows
    local cmd="/mnt/c/Windows/System32/cmd.exe"
    [[ -x "$cmd" ]] || cmd="cmd.exe"
    value="$("$cmd" /d /c "echo %$1%" 2> /dev/null | tr -d '\r')"
    [[ -n "$value" && "$value" != %* ]] || fail "Windows did not return the folder $1."
    wslpath -u "$value"
  fi
}

# @brief Finds a folder of Fusion.
# @param $1 - a folder that replaces it, or an empty string
# @param $2 - the path below the application data of the user
# @return the path
fusion_folder() {
  local base
  if [[ -n "$1" ]]; then
    echo "$1"
    return
  fi
  if [[ "$(uname -s)" == "Darwin" ]]; then
    base="$HOME/Library/Application Support"
  else
    base="$(windows_folder APPDATA)"
    [[ -n "$base" ]] || fail "Fusion does not run on this system."
  fi
  echo "$base/Autodesk/$2"
}

# @brief Checks that a Python can run the tests. The Microsoft Store shows a stub named python, too.
# @param $1 - the command
# @return true (0) if it can
is_usable_python() {
  "$1" -c 'import sys, http.server, unittest; sys.exit(sys.version_info < (3, 10))' > /dev/null 2>&1
}

# @brief Finds a Python of this system.
# @return the command
find_python() {
  local candidate
  for candidate in python3 python py; do
    if command -v "$candidate" > /dev/null && is_usable_python "$candidate"; then
      echo "$candidate"
      return
    fi
  done
  fail "Python 3.10 or later was not found."
}

# @brief Finds the Python of Fusion, so that the add-in is tested with the version that runs it.
# @return the command, or the Python of this system if Fusion is not found
find_fusion_python() {
  local base candidate newest=""
  base="$(windows_folder LOCALAPPDATA)"
  for candidate in "$base"/Autodesk/webdeploy/production/*/Python/python.exe; do
    if [[ -f "$candidate" && ( -z "$newest" || "$candidate" -nt "$newest" ) ]]; then
      newest="$candidate"
    fi
  done
  if [[ -n "$newest" ]] && is_usable_python "$newest"; then
    echo "$newest"
  else
    find_python
  fi
}

# @brief Tests the add-in.
# @param $@ - the server, the watch directory, and the user name and password, or nothing
test_addin() {
  local python
  # With a real watch directory, the Python of this system: in WSL, Fusion's Python needs other paths.
  if [[ $# -gt 0 ]]; then
    python="$(find_python)"
  else
    python="$(find_fusion_python)"
  fi
  echo "Testing the add-in with $("$python" --version | tr -d '\r') ($python)"
  "$python" -B addin/test/test_package.py
  "$python" -B addin/test/test_cncjs_client.py
  if [[ $# -gt 0 ]]; then
    "$python" -B addin/test/test_addin.py "$@"
  else
    "$python" -B test/fake_cncjs.py addin/test/test_addin.py
  fi
}

# @brief Tests the post.
# @param $@ - the server, the watch directory, and the user name and password, or nothing
test_post() {
  local tool python
  for tool in node curl openssl; do
    command -v "$tool" > /dev/null || fail "The tests of the post need $tool."
  done
  echo "Testing the post with Node.js $(node --version)"
  if [[ $# -gt 0 ]]; then
    [[ -d "$2" ]] || fail "$2 does not exist."
    [[ -z "$(ls -A "$2")" ]] || fail "$2 is not empty. The tests only run with an empty watch directory."
    node post/test/run.js "$@"
  else
    python="$(find_python)"
    "$python" -B test/fake_cncjs.py node post/test/run.js
  fi
}

# @brief Describes the state of the files in Git.
# @param $1 - the path
# @return the last commit, and whether there are changes that are not committed
describe_commit() {
  local commit
  commit="$(git log -1 --format='commit %h' -- "$1" 2> /dev/null || true)"
  if [[ -z "$commit" ]]; then
    echo "not committed"
  elif [[ -n "$(git status --porcelain -- "$1")" ]]; then
    echo "$commit with changes that are not committed"
  else
    echo "$commit"
  fi
}

# @brief Checks whether Fusion is running.
# @return true (0) if it is
is_fusion_running() {
  if [[ "$(uname -s)" == "Darwin" ]]; then
    pgrep -f "Autodesk Fusion" > /dev/null
  else
    local tasklist="/mnt/c/Windows/System32/tasklist.exe"
    [[ -x "$tasklist" ]] || tasklist="tasklist.exe"
    { "$tasklist" 2> /dev/null || true; } | grep -i '^Fusion360\.exe' > /dev/null
  fi
}

# @brief Installs the add-in. The new version is completed next to the add-ins and then replaces the
#   installed one as a whole, so that no old files are left.
deploy_addin() {
  local folder target version
  folder="$(fusion_folder "${FUSION_ADDINS:-}" "Autodesk Fusion 360/API/AddIns")"
  [[ -d "$(dirname "$folder")" ]] || fail "$(dirname "$folder") does not exist. Start Fusion once on this computer."
  target="$folder/$ADDIN"
  [[ ! -L "$target" ]] || fail "$target is a link. Remove it first."
  mkdir -p "$folder"

  # Not inside the folder, because Fusion looks for add-ins there. Same disk, so moving is one step.
  staging="$(mktemp -d "$(dirname "$folder")/.$ADDIN-XXXXXX")"
  trap 'rm -rf "${staging:?}"' EXIT
  cp -R "addin/$ADDIN" "$staging/new"
  find "$staging/new" -name __pycache__ -type d -prune -exec rm -rf {} +
  diff -r -x __pycache__ "addin/$ADDIN" "$staging/new" || fail "The copy is not complete."

  if [[ -e "$target" ]]; then
    mv "$target" "$staging/old" || fail "The installed version cannot be replaced. Stop the add-in in Fusion and try again."
  fi
  if ! mv "$staging/new" "$target"; then
    if [[ -e "$staging/old" ]]; then
      mv "$staging/old" "$target"
    fi
    fail "The add-in could not be installed. The installed version was kept."
  fi

  version="$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "$target/$ADDIN.manifest")"
  echo
  echo "Installed $ADDIN $version ($(describe_commit "addin/$ADDIN")) in:"
  echo "  $target"
  if is_fusion_running; then
    echo "Fusion is running: press Shift+S and stop and run $ADDIN to use this version."
  fi
}

# @brief Builds and installs the post.
deploy_post() {
  local folder target temporary
  folder="$(fusion_folder "${FUSION_POSTS:-}" "Fusion 360 CAM/Posts")"
  [[ -d "$folder" ]] || fail "$folder does not exist. Open the Post Library in Fusion once."
  post/build.sh
  target="$folder/$POST"
  temporary="$target.new" # not a .cps file, so Fusion does not list it
  if ! { cp "build/$POST" "$temporary" && cmp "build/$POST" "$temporary" && mv -f "$temporary" "$target"; }; then
    rm -f "$temporary"
    fail "The post could not be installed. An installed version was kept."
  fi
  echo
  echo "Installed $POST in:"
  echo "  $target"
  echo "Check its version on the Info tab of the Post Library."
}

cd "$(dirname "${BASH_SOURCE[0]}")"

action="${1:-}"
part="addin"
[[ $# -eq 0 ]] || shift
if [[ "${1:-}" == "addin" || "${1:-}" == "post" ]]; then
  part="$1"
  shift
fi

case "$action" in
  test)
    [[ $# -eq 0 || $# -eq 2 || $# -eq 4 ]] || { usage; exit 2; }
    "test_$part" "$@"
    ;;
  deploy)
    [[ $# -eq 0 ]] || { usage; exit 2; }
    "test_$part"
    "deploy_$part"
    ;;
  *)
    usage
    exit 2
    ;;
esac

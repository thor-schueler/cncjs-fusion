#!/usr/bin/env bash
#
# Builds grbl-cncjs.cps: Autodesk's Grbl post with the CNCjs upload appended.
#
# Usage: ./build.sh [post.cps]
#   post.cps  a local copy of the Grbl post, used instead of downloading it
#
# Autodesk's post is under Autodesk's copyright. Do not commit or publish it or the result.

set -euo pipefail

readonly POST_URL="https://cam.autodesk.com/posts/download.php?name=grbl"

cd_source="$PWD"
cd "$(dirname "${BASH_SOURCE[0]}")"

# @brief Prints a message and ends the build without changing an earlier result.
# @param $1 - the message
fail() {
  echo "Error: $1" >&2
  exit 1
}

# @brief Checks that a file is an original Grbl milling post that the upload can be appended to.
# @param $1 - the path of the file
check_post() {
  grep -q '^description = "Grbl";' "$1" || fail "This is not Autodesk's Grbl post. Has the download address changed?"
  grep -q '^function onClose()' "$1" || fail "The post has no onClose function, which the upload needs."
  if grep -q 'CNCJS UPLOAD' "$1"; then
    fail "This post already contains the CNCjs upload. Use the original post."
  fi
}

temp="$(mktemp -d)"
trap 'rm -rf "$temp"' EXIT

if [[ $# -gt 0 ]]; then
  [[ "$1" = /* ]] && source_post="$1" || source_post="$cd_source/$1"
  [[ -f "$source_post" ]] || fail "$1 does not exist."
  cp "$source_post" "$temp/grbl.cps"
else
  echo "Downloading $POST_URL"
  curl --fail --silent --show-error --location --max-time 60 --output "$temp/grbl.cps" "$POST_URL" ||
    fail "The download failed. Download the post in a browser and run: ./build.sh <file>"
fi

check_post "$temp/grbl.cps"
cat "$temp/grbl.cps" cncjs-upload.cps > "$temp/grbl-cncjs.cps"
mv "$temp/grbl-cncjs.cps" grbl-cncjs.cps

echo "Autodesk's post: $(grep -m1 -o 'Revision: [0-9]*' "$temp/grbl.cps" || echo 'Revision: unknown'), $(grep -m1 -o 'Date: [0-9-]*' "$temp/grbl.cps" || echo 'Date: unknown')"
echo "Built $PWD/grbl-cncjs.cps"

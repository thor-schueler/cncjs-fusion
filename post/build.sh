#!/usr/bin/env bash
#
# Builds the Grbl post with the CNCjs upload. All files are written to build/ in the root of the
# repository, which Git ignores:
#   build/grbl.cps        Autodesk's original post
#   build/grbl-cncjs.cps  the post for Fusion
#
# Usage: post/build.sh [post.cps]
#   post.cps  a local copy of Autodesk's Grbl post, used instead of downloading it
#
# Autodesk's post is under Autodesk's copyright. Do not commit or publish the content of build/.

set -euo pipefail

readonly POST_URL="https://cam.autodesk.com/posts/download.php?name=grbl"
post_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
build_dir="$(dirname "$post_dir")/build"
readonly post_dir build_dir

# @brief Prints a message and ends the build. The results of an earlier build are kept.
# @param $1 - the message
fail() {
  echo "Error: $1" >&2
  exit 1
}

# @brief Checks that a file is the original Grbl milling post that the upload can be appended to.
# @param $1 - the path of the file
check_post() {
  grep -q '^description = "Grbl";' "$1" || fail "This is not Autodesk's Grbl post. Has the download address changed?"
  grep -q '^function onClose()' "$1" || fail "The post has no onClose function, which the upload needs."
  if grep -q 'CNCJS UPLOAD' "$1"; then
    fail "This post already contains the CNCjs upload. Use the original post."
  fi
}

# @brief Reads a value from the header of Autodesk's post.
# @param $1 - the path of the file
# @param $2 - the name of the value, e.g. Revision
# @return the value, or "unknown"
read_header_value() {
  sed -n "s/.*\$$2: \([0-9-]*\).*/\1/p" "$1" | head -n 1 | grep . || echo "unknown"
}

[[ $# -le 1 ]] || fail "Usage: post/build.sh [post.cps]"

mkdir -p "$build_dir"
# Files are completed here first, so that a failed build does not leave a partial result.
temp_dir="$(mktemp -d "$build_dir/.tmp-XXXXXX")"
trap 'rm -rf "$temp_dir"' EXIT

if [[ $# -eq 1 ]]; then
  [[ -f "$1" ]] || fail "$1 does not exist."
  cp "$1" "$temp_dir/grbl.cps"
else
  echo "Downloading $POST_URL"
  curl --fail --silent --show-error --location --retry 3 --max-time 60 \
    --output "$temp_dir/grbl.cps" "$POST_URL" ||
    fail "The download failed. Download the post in a browser, or use the one of an earlier build: post/build.sh build/grbl.cps"
fi

check_post "$temp_dir/grbl.cps"
cat "$temp_dir/grbl.cps" "$post_dir/cncjs-upload.cps" > "$temp_dir/grbl-cncjs.cps"
mv "$temp_dir/grbl.cps" "$temp_dir/grbl-cncjs.cps" "$build_dir/"

echo "Autodesk's post: revision $(read_header_value "$build_dir/grbl.cps" Revision) of $(read_header_value "$build_dir/grbl.cps" Date)"
echo "Built $build_dir/grbl-cncjs.cps"

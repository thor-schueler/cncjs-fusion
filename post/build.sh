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

# Started with "sh", e.g. dash on Ubuntu: continue with Bash, which the rest of this script needs.
if [ -z "${BASH_VERSION:-}" ]; then
  exec bash "$0" "$@"
fi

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

# @brief Reads the version that is set by hand from the text of cncjs-upload.cps.
# @return the version as major.minor, e.g. "1.0", or nothing if it is missing or not valid
read_major_minor() {
  sed -n 's/^var cncjsPostVersion = "\([0-9]\{1,2\}\.[0-9]\{1,2\}\)";.*/\1/p'
}

# @brief Counts the commits that changed cncjs-upload.cps since its major.minor version was set. The
#   commit that set it is the first one.
# @param $1 - the version as major.minor
# @return the number of commits, or 0 if this version is not committed yet or the complete Git
#   history is missing, e.g. in a ZIP download
count_patch() {
  local committed set_by
  if [[ "$(git -C "$post_dir" rev-parse --is-shallow-repository 2> /dev/null)" != "false" ]]; then
    echo 0
    return
  fi
  committed="$(git -C "$post_dir" show HEAD:./cncjs-upload.cps 2> /dev/null | read_major_minor || true)"
  if [[ "$committed" != "$1" ]]; then
    echo 0
    return
  fi
  set_by="$(git -C "$post_dir" log -1 --format=%H -S"var cncjsPostVersion = \"$1\";" -- cncjs-upload.cps)"
  echo $(($(git -C "$post_dir" rev-list --count "$set_by..HEAD" -- cncjs-upload.cps) + 1))
}

# @brief Converts a version to the whole number that Fusion needs: two digits each for major, minor
#   and patch, without leading zeros.
# @param $1 - the version as major.minor
# @param $2 - the patch
# @return the number, e.g. 10203 for 1.2 and 3
to_fusion_version() {
  echo $((10#${1%.*} * 10000 + 10#${1#*.} * 100 + $2)) # 10# reads 08 as decimal
}

# @brief Checks whether cncjs-upload.cps is exactly as it was committed.
# @return true (0) if it is, false (1) if it has changes or there is no Git history
is_upload_committed() {
  git -C "$post_dir" ls-files --error-unmatch cncjs-upload.cps > /dev/null 2>&1 &&
    git -C "$post_dir" diff --quiet HEAD -- cncjs-upload.cps 2> /dev/null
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
revision="$(read_header_value "$temp_dir/grbl.cps" Revision)"
[[ "$revision" != "unknown" ]] || fail "The post has no revision in its header."
major_minor="$(read_major_minor < "$post_dir/cncjs-upload.cps")"
[[ -n "$major_minor" ]] || fail "cncjs-upload.cps needs a version such as 1.0, with numbers from 0 to 99."
patch="$(count_patch "$major_minor")"
[[ "$patch" -le 99 ]] || fail "Version $major_minor has more than 99 commits. Increase the version in cncjs-upload.cps."
fusion_version="$(to_fusion_version "$major_minor" "$patch")"
is_test_build=true
if [[ "$patch" -gt 0 ]] && is_upload_committed; then
  is_test_build=false
fi
commit="$(git -C "$post_dir" log -1 --format=%H -- cncjs-upload.cps 2> /dev/null || true)"
commit="${commit:-0000000000000000000000000000000000000000}"

# Fusion shows the revision in the header as the version of the post and only accepts a whole number.
{
  sed "s/\$Revision: $revision [0-9a-f]*/\$Revision: $fusion_version $commit/" "$temp_dir/grbl.cps"
  sed -e "s/^var cncjsBasePost = .*/var cncjsBasePost = \"grbl.cps v$revision\";/" \
    -e "s/^var cncjsPostPatch = .*/var cncjsPostPatch = $patch;/" \
    -e "s/^var isCncjsTestBuild = .*/var isCncjsTestBuild = $is_test_build;/" "$post_dir/cncjs-upload.cps"
} > "$temp_dir/grbl-cncjs.cps"
for expected in "\$Revision: $fusion_version $commit" "cncjsBasePost = \"grbl.cps v$revision\";" "cncjsPostPatch = $patch;" \
  "isCncjsTestBuild = $is_test_build;"; do
  grep -qF "$expected" "$temp_dir/grbl-cncjs.cps" || fail "The version could not be written to the post."
done
mv "$temp_dir/grbl.cps" "$temp_dir/grbl-cncjs.cps" "$build_dir/"

echo "Autodesk's post: revision $revision of $(read_header_value "$build_dir/grbl.cps" Date)"
if $is_test_build; then
  echo "Test build: cncjs-upload.cps has changes that are not committed, or the complete Git history is missing."
fi
echo "Built version $major_minor.$patch ($fusion_version in Fusion): $build_dir/grbl-cncjs.cps"

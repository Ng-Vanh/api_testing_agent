#!/usr/bin/env bash
# Tải lại tài liệu môn học từ thư mục Google Drive công khai và trích xuất text.
# Dùng: bash scripts/sync_docs.sh   (cần curl + pdftotext/poppler-utils)
set -euo pipefail
ROOT_ID="1aA8j5qwfoYh3Qxk5KDUj-UeSvYNLuBVL"
cd "$(dirname "$0")/.."

list() { # in: folder id -> out: "kind<TAB>id<TAB>title"
  curl -sL "https://drive.google.com/embeddedfolderview?id=$1" |
    grep -oE 'href="https://drive.google.com/(file/d|drive/folders)/[^/"?]+|flip-entry-title">[^<]*' |
    paste - - | sed -E 's#href="https://drive.google.com/(file/d|drive/folders)/([^\t]*)\tflip-entry-title">(.*)#\1\t\2\t\3#'
}
sync() { # $1 folder id, $2 dest dir
  mkdir -p "$2"
  list "$1" | while IFS=$'\t' read -r kind id title; do
    if [[ $kind == drive/folders ]]; then sync "$id" "$2/$(echo "$title" | tr ' ' '_')"
    else
      [[ -f "$2/$title" ]] && { echo "skip  $2/$title"; continue; }
      echo "fetch $2/$title"
      curl -sL "https://drive.usercontent.google.com/download?id=$id&export=download&confirm=t" -o "$2/$title"
    fi
  done
}
sync "$ROOT_ID" docs/drive
mkdir -p docs/text
find docs/drive -name '*.pdf' | while read -r f; do
  t="docs/text/$(basename "${f%.pdf}").txt"; [[ -f $t ]] || pdftotext -layout "$f" "$t"
done

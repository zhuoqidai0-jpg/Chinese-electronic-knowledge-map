#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
archive=electrolingua-20261217.tar.gz.gpg
target=${1:-"$HOME/electrolingua-data"}
[[ $target == /* && ! -e $target && ! -L $target ]] || {
  echo "请指定尚不存在的绝对目录，已有库不会被覆盖。" >&2
  exit 1
}
command -v gpg >/dev/null
if command -v sha256sum >/dev/null; then
  sha256sum -c SHA256SUMS
else
  shasum -a 256 -c SHA256SUMS
fi
mkdir -p "$(dirname "$target")"
work=$(mktemp -d "$(dirname "$target")/.electro.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
if [[ -n ${ELECTRO_KEY_FILE:-} ]]; then
  key=$(tr -d '\r\n' < "$ELECTRO_KEY_FILE")
else
  read -rs -p "数据包口令（输入不回显） " key
  echo
fi
printf '%s\n' "$key" | gpg --batch --no-symkey-cache --pinentry-mode loopback \
  --passphrase-fd 0 --output "$work/data.tar.gz" --decrypt "$archive"
unset key
tar -xzf "$work/data.tar.gz" -C "$work"
test -s "$work/dataset/out/electro.db"
test -s "$work/dataset/out/processing.sqlite"
test -s "$work/dataset/manifest.json"
mv "$work/dataset" "$target"
echo "恢复完成。请将 ELECTRO_DATA 设置为 $target/out"

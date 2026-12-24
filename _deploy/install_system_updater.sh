#!/usr/bin/env bash
set -Eeuo pipefail

source_dir=$1
instance=$2
account=$3
version=$4
[[ $instance =~ ^(main|test|stable)$ && $account =~ ^coincock-app(-stb)?$ && $version =~ ^[0-9]{4}$ ]]
getent group "$account" >/dev/null

install -d -m 0755 /opt/coincock/bin /opt/coincock/updater /etc/coincock/updaters
install -d -m 0700 /var/lib/coincock-updater "/var/lib/coincock-updater/$instance"
if [[ ! -x /opt/coincock/bin/gh || ! -x /opt/coincock/bin/uv ]]; then
  work=$(mktemp -d)
  trap 'rm -f -- "$work/gh.tar.gz" "$work/gh" "$work/uv.tar.gz" "$work/uv"; rmdir -- "$work"' EXIT
  case $(uname -m) in
    x86_64) architecture=amd64; checksum=ca6e7641214fbd0e21429cec4b64a7ba626fd946d8f9d6d191467545b092015e
      uv_arch=x86_64; uv_checksum=c2def3db178ade63933fa15ffc96e882c196ce53e06173dcee05b36c5f6f68f5 ;;
    aarch64) architecture=arm64; checksum=b1a0c0a0fcf18524e36996caddc92a062355ed014defc836203fe20fba75a38e
      uv_arch=aarch64; uv_checksum=f8e23ec786b18660ade6b033b6191b7e9c283c872eeb8c4531d56a873decf160 ;;
    *) exit 1 ;;
  esac
  if [[ ! -x /opt/coincock/bin/gh ]]; then
    artifact="gh_2.83.2_linux_$architecture"
    curl --proto '=https' --proto-redir '=https' -fsSL --max-time 120 \
      "https://github.com/cli/cli/releases/download/v2.83.2/$artifact.tar.gz" -o "$work/gh.tar.gz"
    printf '%s  %s\n' "$checksum" "$work/gh.tar.gz" | sha256sum --check --status
    tar -xOzf "$work/gh.tar.gz" "$artifact/bin/gh" > "$work/gh"
    install -m 0755 "$work/gh" /opt/coincock/bin/gh
  fi
  if [[ ! -x /opt/coincock/bin/uv ]]; then
    artifact="uv-$uv_arch-unknown-linux-gnu"
    curl --proto '=https' --proto-redir '=https' -fsSL --max-time 120 \
      "https://github.com/astral-sh/uv/releases/download/0.9.18/$artifact.tar.gz" -o "$work/uv.tar.gz"
    printf '%s  %s\n' "$uv_checksum" "$work/uv.tar.gz" | sha256sum --check --status
    tar -xOzf "$work/uv.tar.gz" "$artifact/uv" > "$work/uv"
    install -m 0755 "$work/uv" /opt/coincock/bin/uv
  fi
fi

for file in system_updater.py server_update_config.py server_update_packages.py build_server_bundle.py; do
  install -m 0644 "$source_dir/$file" "/opt/coincock/updater/$file"
done
for file in release_signature.py release-signing.pub; do
  install -m 0644 "$source_dir/../backend/main_app/$file" "/opt/coincock/updater/$file"
done
for unit in coincock-updater.service coincock-updater.socket coincock-updater-recover.service coincock-updater-recover.timer; do
  install -m 0644 "$source_dir/$unit" "/etc/systemd/system/${unit%.*}@.${unit##*.}"
done
dropin="/etc/systemd/system/coincock-updater@$instance.socket.d"
install -d -m 0755 "$dropin"
printf '[Socket]\nSocketGroup=%s\n' "$account" > "$dropin/10-account.conf"
installed="/var/lib/coincock-updater/$instance/installed"
if [[ ! -e $installed ]]; then
  (umask 077; printf '%s\n' "$version" > "$installed")
fi

#!/usr/bin/env bash
set -Eeuo pipefail
# __COINCOCK_UNINSTALL_I18N__

log() {
  printf '[UNINSTALL] %s\n' "${ui[$1]}"
}

if (( EUID != 0 )); then
  exec sudo -- bash "$0" "$@"
fi
if [[ $# -ne 1 || "$1" != --purge || ! -f /var/lib/coincock/installation ]]; then
  log uninstall_usage >&2
  exit 2
fi

trap 'log uninstall_failed >&2' ERR
log uninstall_services
if [[ -f /etc/systemd/system/coincock.service ]]; then
  systemctl disable --now coincock.service
fi
if [[ -f /etc/systemd/system/coincock-proxy.service ]]; then
  systemctl disable --now coincock-proxy.service
fi
if [[ -f /etc/systemd/system/coincock-webhook.service ]]; then
  systemctl disable --now coincock-webhook.service
fi
if [[ -f /etc/systemd/system/coincock-apple-web.service ]]; then
  systemctl disable --now coincock-apple-web.service
fi
if [[ -f /etc/systemd/system/coincock-updater@.socket ]]; then
  systemctl disable --now coincock-updater-recover@main.timer coincock-updater@main.socket
  systemctl stop coincock-updater@main.service coincock-updater-recover@main.service
fi
log uninstall_service_accounts
if [[ -f /var/lib/coincock/operator-rule ]]; then
  rm -f -- /etc/sudoers.d/coincock-operator
fi
if [[ -f /var/lib/coincock/backend-account ]] && getent passwd coincock-app >/dev/null; then
  userdel coincock-app
fi
if [[ -f /var/lib/coincock/proxy-account ]] && getent passwd coincock-proxy >/dev/null; then
  userdel coincock-proxy
fi
log uninstall_config
rm -f -- /etc/profile.d/coincock-cc.sh /etc/tmpfiles.d/coincock-lifecycle.conf \
  /var/log/coincock/coincock.service.jsonl \
  /etc/systemd/system/coincock.service /etc/systemd/system/coincock-proxy.service \
  /etc/systemd/system/coincock-webhook.service /etc/systemd/system/coincock-apple-web.service
rmdir --ignore-fail-on-non-empty -- /var/log/coincock 2>/dev/null || :
systemctl daemon-reload
log uninstall_operator
if [[ -f /var/lib/coincock/operator-account ]] && getent passwd coincock-ops >/dev/null; then
  if loginctl show-user coincock-ops >/dev/null 2>&1; then
    operator_uid=$(id -u coincock-ops)
    loginctl terminate-user coincock-ops
    systemctl stop "user@$operator_uid.service"
  fi
  userdel --remove coincock-ops
fi
log uninstall_files
rm -f -- /usr/local/bin/coincock
rm -f -- /etc/systemd/system/coincock-updater@.{service,socket} \
  /etc/systemd/system/coincock-updater-recover@.{service,timer} \
  /etc/systemd/system/coincock-updater@main.socket.d/10-account.conf
rmdir --ignore-fail-on-non-empty -- /etc/systemd/system/coincock-updater@main.socket.d 2>/dev/null || :
systemctl daemon-reload
rm -rf -- /var/lib/coincock-updater/main
rmdir --ignore-fail-on-non-empty -- /var/lib/coincock-updater 2>/dev/null || :
rm -rf -- /opt/coincock /etc/coincock /var/lib/coincock
log uninstall_complete

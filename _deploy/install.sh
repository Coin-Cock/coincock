#!/usr/bin/env bash
set -Eeuo pipefail
umask 022
# __COINCOCK_I18N__

msg() {
  local key=$1
  shift
  printf "${ui[$key]}" "$@"
}

say() {
  msg "$@"
  printf "\n"
}

if (( EUID != 0 )); then
  exec sudo -- bash "$0" "$@"
fi

exec 3>&1 4>&2
# __COINCOCK_BANNER__
printf '\n%s\n\n' "$(msg intro "$installer_release_version")"

total_steps=14
completed_steps=0
step_name=
spinner_pid=
failure_reason=
interrupted=0
terminal_columns=0
if [[ -t 4 && ${TERM:-dumb} != dumb ]]; then
  terminal_columns=$(tput cols 2>/dev/null) || terminal_columns=80
fi

draw_progress() {
  local percent filled bar_full bar_empty
  percent=$((completed_steps * 100 / total_steps))
  filled=$((completed_steps * 16 / total_steps))
  printf -v bar_full '%*s' "$filled" ''
  printf -v bar_empty '%*s' "$((16 - filled))" ''
  printf '[%s%s] %3d%% | %s' "${bar_full// /█}" "${bar_empty// /░}" "$percent" "$1" >&4
}

spin() {
  local frame
  while :; do
    for frame in '/' '-' '\' '|'; do
      sleep 0.12
      printf '\r\033[2K' >&4
      draw_progress "$(msg working "$step_name") $frame"
    done
  done
}

stop_spinner() {
  if [[ -n "$spinner_pid" ]]; then
    kill "$spinner_pid" 2>/dev/null || :
    wait "$spinner_pid" 2>/dev/null || :
    spinner_pid=
    printf '\r\033[2K' >&4
  fi
}

complete_step() {
  stop_spinner
  completed_steps=$((completed_steps + 1))
  printf '[%02d/%02d] %s\n' "$completed_steps" "$total_steps" "$(msg step_done "$step_name")" >&4
}

start_step() {
  local LC_ALL=C.UTF-8
  if [[ -n "$step_name" ]]; then complete_step; fi
  step_name=$1
  exec > "$stage/step-output" 2>&1
  if (( terminal_columns > 34 + 2 * ${#step_name} )); then
    draw_progress "$(msg working "$step_name") |"
    spin &
    spinner_pid=$!
  else
    draw_progress "$(msg working "$step_name")"
    printf '\n' >&4
  fi
}

fail() {
  failure_reason=$1
  exit "${2:-1}"
}

stage=$(mktemp -d) || { say temp_failed >&4; exit 1; }
operator_rule_stage=
owns_installation=0
finish() {
  local status=$?
  exec 1>&3 2>&4
  stop_spinner
  if (( status != 0 )); then
    if (( interrupted )); then
      draw_progress "$(msg interrupted "$step_name")"
    else
      draw_progress "$(msg failed "$step_name")"
    fi
    printf '\n' >&4
    if [[ -n "$failure_reason" ]]; then printf '%s\n' "$failure_reason" >&4; fi
    if [[ -s "$stage/step-output" ]]; then
      printf '\n' >&4; say details >&4
      cat "$stage/step-output" >&4 || :
    fi
    if (( owns_installation == 1 )) && [[ -f /var/lib/coincock/installation ]]; then
      printf '\n' >&4; say cleanup >&4
      if bash "$stage/deploy/uninstall.sh" --purge; then
        say cleanup_done >&4
      else
        say cleanup_failed >&4
      fi
    fi
  else
    complete_step
  fi
  if [[ -n "$operator_rule_stage" ]]; then rm -f -- "$operator_rule_stage"; fi
  rm -rf -- "$stage"
  if (( status == 0 )); then
    print_connection_summary
    draw_progress "$(msg complete)"
    printf '\n' >&4
    print_operator_summary
  fi
  return "$status"
}
trap finish EXIT
trap 'interrupted=1; exit 130' INT
trap 'interrupted=1; exit 143' TERM

start_step "$(msg step_check)"
address=
operator_key=
operator_rule=/etc/sudoers.d/coincock-operator
while (( $# )); do
  case "$1" in
    --address) [[ -z "$address" ]] && address=${2-} || fail "$(msg address_twice)" 2 ;;
    --ssh-public-key) [[ -z "$operator_key" ]] && operator_key=${2-} || fail "$(msg key_twice)" 2 ;;
    *) fail "$(msg unknown_option "$1")" 2 ;;
  esac
  if [[ -z "${2-}" ]]; then fail "$(msg missing_value "$1")" 2; fi
  shift 2
done
if [[ -n "$operator_key" ]]; then
  if [[ ! "$operator_key" =~ ^ssh-ed25519[[:blank:]]+([A-Za-z0-9+/]+={0,2})([[:blank:]][^[:cntrl:]]*)?$ ]]; then
    fail "$(msg invalid_key)" 2
  fi
  operator_key="ssh-ed25519 ${BASH_REMATCH[1]}"
fi
. /etc/os-release
if [[ "$ID" != ubuntu ]] || ! dpkg --compare-versions "$VERSION_ID" ge 22.04 || [[ ! -d /run/systemd/system ]]; then
  fail "$(msg unsupported_os)"
fi
if [[ -e /opt/coincock || -e /etc/coincock || -e /var/lib/coincock || -e /usr/local/bin/coincock || -e "$operator_rule" || -L "$operator_rule" ]]; then
  fail "$(msg already_installed)"
fi
for name in coincock-app coincock-proxy coincock-ops; do
  if getent passwd "$name" >/dev/null || getent group "$name" >/dev/null; then
    fail "$(msg account_exists "$name")"
  fi
done
if [[ -e /home/coincock-ops || -L /home/coincock-ops ]]; then
  fail "$(msg home_exists)"
fi
for command in curl tar openssl python3 useradd passwd getent awk chpasswd systemctl systemd-run ss visudo; do
  command -v "$command" >/dev/null || fail "$(msg command_missing "$command")"
done
if [[ -n "$operator_key" ]]; then
  ssh-keygen -lf <(printf '%s\n' "$operator_key") >/dev/null ||
    fail "$(msg key_check_failed)"
fi
for port in 27941 27841; do
  listeners=$(ss -H -ltn "sport = :$port")
  if [[ -n "$listeners" ]]; then
    fail "$(msg port_in_use "$port")"
  fi
done

start_step "$(msg step_unpack)"
payload_line=$(awk '/^__COINCOCK_PAYLOAD__$/ {print NR + 1; exit}' "$0")
[[ -n "$payload_line" ]] || fail "$(msg payload_missing)"
tail -n "+$payload_line" "$0" | tar -xzf - -C "$stage" ||
  fail "$(msg unpack_failed)"

start_step "$(msg step_address)"
if [[ -z "$address" ]]; then
  address=$(ip -j address show scope global | python3 -c '
import ipaddress, json, sys
addresses = [ipaddress.ip_address(a["local"]) for i in json.load(sys.stdin) for a in i.get("addr_info", [])]
print(next((str(a) for a in sorted(addresses, key=lambda a: a.version) if a.is_global), ""))
')
fi
address=$(python3 -c 'import ipaddress,sys; a=ipaddress.ip_address(sys.argv[1]); assert a.is_global; print(a.compressed)' "$address") ||
  fail "$(msg no_address)"
case $(uname -m) in
  x86_64) caddy_arch=amd64 ;;
  aarch64) caddy_arch=arm64 ;;
  *) fail "$(msg unsupported_arch)" ;;
esac

start_step "$(msg step_uv)"
curl --proto '=https' -fsSL https://astral.sh/uv/0.9.18/install.sh -o "$stage/uv-install.sh" ||
  fail "$(msg uv_download_failed)"
UV_UNMANAGED_INSTALL="$stage/uv" sh "$stage/uv-install.sh" ||
  fail "$(msg uv_install_failed)"

start_step "$(msg step_caddy)"
caddy_version=2.11.9
caddy_asset="caddy_${caddy_version}_linux_${caddy_arch}.tar.gz"
caddy_url="https://github.com/caddyserver/caddy/releases/download/v$caddy_version"
curl --proto '=https' -fsSL "$caddy_url/$caddy_asset" -o "$stage/$caddy_asset" &&
  curl --proto '=https' -fsSL "$caddy_url/caddy_${caddy_version}_checksums.txt" -o "$stage/caddy-sha256.txt" ||
  fail "$(msg caddy_download_failed)"
checksum=$(grep -F "$caddy_asset" "$stage/caddy-sha256.txt" | awk '{print $1}') &&
  [[ "$checksum" =~ ^[a-f0-9]{128}$ ]] ||
  fail "$(msg checksum_missing)"
(cd "$stage"; printf '%s  %s\n' "$checksum" "$caddy_asset" | sha512sum --check --status) ||
  fail "$(msg checksum_failed)"
tar -xzf "$stage/$caddy_asset" -C "$stage" caddy

start_step "$(msg step_copy)"
install -d /opt/coincock /etc/coincock /var/lib/coincock
touch /var/lib/coincock/installation
owns_installation=1
install -d /opt/coincock/bin /etc/coincock/caddy
cp -R "$stage/backend" "$stage/deploy" /opt/coincock/
install -m 0644 /opt/coincock/backend/main_app/two_step_reset.py /opt/coincock/deploy/two_step_reset.py
install -m 0644 /opt/coincock/backend/main_app/apple_web_release.py /opt/coincock/deploy/apple_web_release.py
install -m 0644 /opt/coincock/backend/main_app/release_signature.py /opt/coincock/deploy/release_signature.py
install -m 0644 /opt/coincock/backend/main_app/release-signing.pub /opt/coincock/deploy/release-signing.pub
install -m 0755 "$stage/caddy" /opt/coincock/bin/caddy
install -m 0755 "$stage/uv/uv" /opt/coincock/bin/uv

start_step "$(msg step_python)"
export UV_PYTHON_INSTALL_DIR=/opt/coincock/python
export UV_PYTHON_BIN_DIR="$stage/uv"
export UV_CACHE_DIR="$stage/uv-cache"
export UV_NO_PROGRESS=1
"$stage/uv/uv" python install 3.12
"$stage/uv/uv" venv --python 3.12 /opt/coincock/venv

start_step "$(msg step_dependencies)"
"$stage/uv/uv" pip install --python /opt/coincock/venv/bin/python -r /opt/coincock/backend/requirements.txt
chmod -R a+rX /opt/coincock

start_step "$(msg step_accounts)"
useradd --system --user-group --no-create-home --home-dir /var/lib/coincock/backend --shell /usr/sbin/nologin coincock-app
touch /var/lib/coincock/backend-account
useradd --system --user-group --no-create-home --shell /usr/sbin/nologin coincock-proxy
touch /var/lib/coincock/proxy-account
useradd --create-home --home-dir /home/coincock-ops --user-group --shell /bin/bash coincock-ops
touch /var/lib/coincock/operator-account
chmod 0700 /home/coincock-ops
operator_password_ready=0
root_password_status=$(LC_ALL=C passwd -S root) || fail "$(msg operator_password_failed)"
if [[ "$root_password_status" == 'root P '* ]]; then
  getent shadow root |
    awk -F: '$1 == "root" && $2 != "" && $2 !~ /^[!*]/ { print "coincock-ops:" $2; found = 1 }
             END { if (!found) exit 1 }' |
    chpasswd --encrypted || fail "$(msg operator_password_failed)"
  operator_password_ready=1
fi
if [[ -n "$operator_key" ]]; then
  install -d -m 0700 -o coincock-ops -g coincock-ops /home/coincock-ops/.ssh
  printf '%s\n' "$operator_key" > "$stage/operator-key"
  install -m 0600 -o coincock-ops -g coincock-ops "$stage/operator-key" /home/coincock-ops/.ssh/authorized_keys
fi
install -d -m 0700 -o coincock-app -g coincock-app /var/lib/coincock/backend /var/lib/coincock/backend/data
install -d -m 0700 -o coincock-app -g coincock-app /var/lib/coincock/backend/update
install -d -m 0755 -o coincock-app -g coincock-app /var/lib/coincock/apple-web-content
mv /opt/coincock/backend/version_release /var/lib/coincock/backend/version_release
chown coincock-app:coincock-app /var/lib/coincock/backend/version_release
chmod 0600 /var/lib/coincock/backend/version_release
install -d -m 0700 -o coincock-proxy -g coincock-proxy /var/lib/coincock/proxy
ln -s /var/lib/coincock/backend/data /opt/coincock/backend/data

start_step "$(msg step_https)"
printf 'address = "%s"\nlanguage = "%s"\n' "$address" "$installer_language" > /etc/coincock/installation.toml
printf 'COINCOCK_LIFECYCLE_LANGUAGE=%s\n' "$installer_language" > /etc/coincock/lifecycle-language
install -m 0644 "$stage/deploy/coincock-lifecycle.conf" /etc/tmpfiles.d/coincock-lifecycle.conf
systemd-tmpfiles --create /etc/tmpfiles.d/coincock-lifecycle.conf
authority=$address
if [[ "$address" == *:* ]]; then authority="[$address]"; fi
webhook_origin="https://$authority"
printf 'COINCOCK_AUTH_ORIGIN=https://%s:27841\nCOINCOCK_AUTH_CA_FILE=/var/lib/coincock/coincock-ca.crt\nCOINCOCK_AUTH_WEB_SITE=/etc/coincock/caddy/AppleWeb.Caddyfile\n' \
  "$authority" > /etc/coincock/authorization-endpoint
printf 'COINCOCK_WEBHOOK_ORIGIN=%s\n' "$webhook_origin" > /etc/coincock/webhook-endpoint
python3 -B - "$stage/deploy/https_gateway.py" "$authority" <<'PY' > /etc/coincock/caddy/Caddyfile
import runpy, sys
print(runpy.run_path(sys.argv[1])["build_config"](sys.argv[2], 27841, 27941), end="")
PY
services=(coincock.service coincock-proxy.service)
webhook_listener=$(ss -H -ltn 'sport = :443')
if [[ -n "$webhook_listener" ]]; then
  touch /etc/coincock/webhook-port-443-in-use
else
  install -d -m 0700 -o coincock-proxy -g coincock-proxy /var/lib/coincock/webhook
  python3 -B "$stage/deploy/webhook_caddy.py" --admin unix//run/coincock-webhook/admin.sock "$webhook_origin" \
    "$stage/backend/strategies/alert_modules/webhook_constants.py" > /etc/coincock/caddy/Webhook.Caddyfile
  runuser -u coincock-proxy -- env XDG_DATA_HOME=/var/lib/coincock/webhook XDG_CONFIG_HOME=/var/lib/coincock/webhook \
    /opt/coincock/bin/caddy adapt --validate --adapter caddyfile --config /etc/coincock/caddy/Webhook.Caddyfile >/dev/null
  services+=(coincock-webhook.service)
fi
for service in "${services[@]}"; do
  install -m 0644 "/opt/coincock/deploy/$service" /etc/systemd/system/
done
install -m 0755 /opt/coincock/deploy/coincock /usr/local/bin/coincock
install -m 0644 /opt/coincock/deploy/coincock-cc.sh /etc/profile.d/coincock-cc.sh
backend_version=$(cat '/opt/coincock/backend/version_backend (Only For Release)')
bash "$stage/deploy/install_system_updater.sh" "$stage/deploy" main coincock-app "$backend_version"
python3 -B - "$address" "$installer_language" <<'PY' > /etc/coincock/updaters/main.json
import json, sys
print(json.dumps({
    "instance": "main", "account": "coincock-app", "address": sys.argv[1], "language": sys.argv[2],
    "download": "/var/lib/coincock/backend/update/download", "deploy": "/opt/coincock/deploy",
    "control_port": 27841, "backend_port": 27941, "backend_unit": "coincock.service",
    "proxy_unit": "coincock-proxy.service", "control_site": "/etc/coincock/caddy/Caddyfile",
    "caddy": "/opt/coincock/bin/caddy", "control_admin": "unix//run/coincock-caddy/admin.sock",
    "proxy_admin": "unix//run/coincock-caddy/admin.sock", "webhook_ports": [27941],
    "webhook_site": "/etc/coincock/caddy/Webhook.Caddyfile", "webhook_unit": "coincock-webhook.service",
    "webhook_admin": "unix//run/coincock-webhook/admin.sock", "webhook_caddy": "/opt/coincock/bin/caddy",
}))
PY

start_step "$(msg step_start)"
systemctl daemon-reload
systemctl enable --now coincock-updater@main.socket coincock-updater-recover@main.timer
systemctl enable --now "${services[@]}"

start_step "$(msg step_ready)"
coincock check --wait ||
  fail "$(msg ready_failed)"

start_step "$(msg step_permissions)"
install -m 0644 /var/lib/coincock/proxy/caddy/pki/authorities/local/root.crt /var/lib/coincock/coincock-ca.crt
operator_rule_stage=$(mktemp /etc/sudoers.d/.coincock-operator.XXXXXXXX)
printf 'coincock-ops ALL=(root) NOPASSWD: /usr/local/bin/coincock\n' > "$operator_rule_stage"
chmod 0440 "$operator_rule_stage"
visudo -cf "$operator_rule_stage"
touch /var/lib/coincock/operator-rule
if ! ln -T -- "$operator_rule_stage" "$operator_rule"; then
  rm -f -- /var/lib/coincock/operator-rule
  exit 1
fi
visudo -c
runuser -u coincock-ops -- sudo -n -l /usr/local/bin/coincock status >/dev/null

print_connection_summary() {
  printf '\n'; say first_connection
  say firewall
  if [[ -n "$webhook_listener" ]]; then
    say webhook_disabled
  else
    say webhook_firewall
  fi
  say pair
  say trust_ca
  printf '%s\n\n' "$auth_summary"
}

print_operator_summary() {
  printf '\n%s\n' '------------------------------------------------------------'
  say operator_heading
  printf '%s\n\n' '------------------------------------------------------------'
  say operator
  if (( operator_password_ready )); then
    say operator_password_login
    printf '  ssh coincock-ops@%s\n' "$address"
    if [[ -z "$operator_key" ]]; then
      printf '\n'; say operator_optional_key
    fi
  elif [[ -z "$operator_key" ]]; then
    say operator_no_password
    say operator_key_guide
  fi
  if [[ -n "$operator_key" ]]; then
    printf '\n'; say operator_key_ready
    if (( ! operator_password_ready )); then
      printf '  ssh coincock-ops@%s\n' "$address"
    fi
  fi
  printf '\n'; say operator_help
  printf '  coincock help\n\n'
}

start_step "$(msg step_pair)"
auth_summary=$(coincock get auth)
exit 0

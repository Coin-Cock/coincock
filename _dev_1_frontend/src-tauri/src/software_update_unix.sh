action=$1
platform=$2
target=$3
parent=${target%/*}

check_location() {
    [ -d "$parent" ] && [ -w "$parent" ] || return 1
    case "$platform" in
        linux) [ -f "$target" ] && [ -x "$target" ] ;;
        macos) [ -d "$target/Contents/MacOS" ] ;;
        *) return 1 ;;
    esac
}

if [ "$action" = check ]; then
    check_location
    exit $?
fi

umask 077
root=$4
package=$5
pid=$6
expected_sha256=$7
backup=$root/previous-app
staging=
mounted=false
outcome=failed

cleanup() {
    [ -n "$staging" ] || return 0
    if "$mounted"; then /usr/bin/hdiutil detach "$staging/media" -quiet || return 1; fi
    if [ ! -e "$target" ] && [ -e "$staging/displaced" ]; then
        mv "$staging/displaced" "$target" || return 1
    fi
    rm -rf "$staging"
}
trap cleanup EXIT

copy_app() {
    if [ "$platform" = macos ]; then
        /usr/bin/ditto "$1" "$2"
    else
        cp -p "$1" "$2"
    fi
}

stage_update() {
    if [ "$platform" = linux ]; then
        cp "$package" "$staging/staged" || return 1
        digest=$(sha256sum < "$staging/staged") || return 1
        [ "${digest%% *}" = "$expected_sha256" ] && chmod 755 "$staging/staged"
        return
    fi
    cp "$package" "$staging/package.dmg" || return 1
    digest=$(/usr/bin/shasum -a 256 < "$staging/package.dmg") || return 1
    [ "${digest%% *}" = "$expected_sha256" ] || return 1
    mkdir "$staging/media" || return 1
    /usr/bin/hdiutil attach "$staging/package.dmg" -readonly -nobrowse -mountpoint "$staging/media" -quiet || return 1
    mounted=true
    set -- "$staging/media/"*.app
    [ "$#" -eq 1 ] && [ -d "$1" ] || return 1
    identifier=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$1/Contents/Info.plist") || return 1
    [ "$identifier" = app.coincock.desktop ] || return 1
    /usr/bin/codesign --verify --deep --strict "$1" || return 1
    copy_app "$1" "$staging/staged" || return 1
    /usr/bin/hdiutil detach "$staging/media" -quiet || return 1
    mounted=false
}

replace_app() {
    if [ "$platform" = linux ]; then
        mv -f "$staging/staged" "$target"
        return
    fi
    mv "$target" "$staging/displaced" || return 1
    if ! mv "$staging/staged" "$target"; then
        mv "$staging/displaced" "$target"
        return 1
    fi
}

write_outcome() {
    printf '%s' "$outcome" > "$root/outcome.next" && mv -f "$root/outcome.next" "$root/outcome"
}

restart_app() {
    if [ "$platform" = macos ]; then
        /usr/bin/open -n "$target"
    else
        "$target" </dev/null >/dev/null 2>&1 &
        child=$!
        sleep 2
        kill -0 "$child" 2>/dev/null || wait "$child"
    fi
}

attempt=0
while kill -0 "$pid" 2>/dev/null; do
    [ "$attempt" -lt 30 ] || { write_outcome; exit 1; }
    attempt=$((attempt + 1))
    sleep 1
done

if check_location && staging=$(mktemp -d "$parent/.coincock-update.XXXXXXXX"); then
    if [ "$action" = install ]; then
        if stage_update && copy_app "$target" "$backup" && replace_app; then
            outcome=installed
        fi
    elif copy_app "$backup" "$staging/staged" && replace_app; then
        outcome=rolled_back
    else
        outcome=rollback_failed
    fi
elif [ "$action" = rollback ]; then
    outcome=rollback_failed
fi

write_outcome
if ! restart_app && [ "$outcome" = installed ]; then
    outcome=failed
    if [ -e "$staging/displaced" ]; then
        mv "$staging/displaced" "$staging/original" || exit 1
    fi
    if copy_app "$backup" "$staging/staged" && replace_app; then
        write_outcome
        restart_app
    else
        write_outcome
    fi
fi

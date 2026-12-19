case "$(/usr/bin/id -un)" in
    coincock-ops|coincock-ops-stb)
        cc() { /usr/local/bin/coincock "$@"; }
        ;;
esac

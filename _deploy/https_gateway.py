"""Render the user-facing HTTPS reverse proxy from an instance profile."""


def control_body_limits():
    return """    @pair_body path /authorization/pair
    @profile_avatar_body path /authorization/profile/avatar
    @monitor_avatar_body path /telegram-monitor/cards/*/avatar /discord-monitor/cards/*/avatar
    @ledger_batch_body path /account/profit-loss-ledgers/import/*/batches/*
    request_body @pair_body {
        max_size 2048
    }
    request_body @profile_avatar_body {
        max_size 98304
    }
    request_body @monitor_avatar_body {
        max_size 2359296
    }
    request_body @ledger_batch_body {
        max_size 1048576
    }
    request_body {
        max_size 4194304
    }
"""


def build_config(authority, control_port, backend_port, *, admin="unix//run/coincock-caddy/admin.sock", encode=False):
    compression = "    encode gzip zstd\n" if encode else ""
    return f"""{{
    admin {admin}
    skip_install_trust
    auto_https disable_redirects
}}

https://{authority}:{control_port} {{
    tls internal
{compression}    @webhooks path /webhooks /webhooks/*
    respond @webhooks 404
{control_body_limits()}    reverse_proxy 127.0.0.1:{backend_port}
}}
"""

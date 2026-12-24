"""Render the one-click installer's public Webhook HTTPS gateway."""

import argparse
import runpy


def build_route(port, rules):
    task_pattern = rules["WEBHOOK_TASK_ID_PATTERN"]
    token_pattern = rules["WEBHOOK_TOKEN_PATTERN"]
    return f"""    @webhook_{port} {{
        method POST
        path_regexp webhook_{port} ^/webhooks/{port}/{task_pattern}/{token_pattern}$
    }}
    handle @webhook_{port} {{
        request_body {{
            max_size 65536
        }}
        reverse_proxy 127.0.0.1:{port}
    }}
"""


def build_config(public_origin, rules, *, ports=(27941,), admin="off", routes=None):
    address, origin = rules["parse_webhook_origin"](public_origin)
    route_text = "".join(build_route(port, rules) for port in ports) if routes is None else "".join(routes)
    return f"""{{
    admin {admin}
    auto_https disable_redirects
    default_sni {address}
    servers {{
        protocols h1 h2
    }}
}}

{origin}:443 {{
    log_skip /webhooks/*
    tls {{
        issuer acme {{
            dir https://acme-v02.api.letsencrypt.org/directory
            profile shortlived
            disable_http_challenge
        }}
    }}
{route_text}    handle {{
        respond 404
    }}
}}
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--admin", default="off")
    parser.add_argument("public_origin")
    parser.add_argument("webhook_rules")
    args = parser.parse_args()
    rules = runpy.run_path(args.webhook_rules)
    print(build_config(args.public_origin, rules, admin=args.admin), end="")


if __name__ == "__main__":
    main()

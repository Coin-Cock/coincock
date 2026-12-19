"""Render the one-click installer's public TradingView HTTPS gateway."""

import argparse
import ipaddress
import runpy


def build_config(public_ip, tradingview_ips):
    address = ipaddress.ip_address(public_ip)
    host = f"[{address}]" if address.version == 6 else str(address)
    ips = " ".join(sorted(tradingview_ips))
    return f"""{{
    admin off
    auto_https disable_redirects
    default_sni {address}
    servers {{
        protocols h1 h2
    }}
}}

https://{host}:443 {{
    tls {{
        issuer acme {{
            dir https://acme-v02.api.letsencrypt.org/directory
            profile shortlived
            disable_http_challenge
        }}
    }}
    @tradingview {{
        method POST
        remote_ip {ips}
        path_regexp trading_webhook ^/webhooks/27941/[0-9a-z]{{4}}t$
    }}
    handle @tradingview {{
        request_body {{
            max_size 65536
        }}
        reverse_proxy 127.0.0.1:27941
    }}
    handle {{
        respond 404
    }}
}}
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("public_ip")
    parser.add_argument("source_allowlist")
    args = parser.parse_args()
    ips = runpy.run_path(args.source_allowlist)["TRADINGVIEW_IPS"]
    print(build_config(args.public_ip, ips), end="")


if __name__ == "__main__":
    main()

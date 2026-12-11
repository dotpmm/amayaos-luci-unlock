#!/usr/bin/env python3
"""
Verify that the LuCI ACL unlock exposes the full admin interface.

this script logs in through the LuCI CGI with the credentials from .env,
requests the main admin pages, flags known permission errors, and logs out
through LuCI so the vendor single-session lock is released.

Usage:
    python3 scripts/luci_probe.py
    python3 scripts/luci_probe.py ../.env
"""

import http.cookiejar
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

ENV = os.environ.get("ROUTER_ENV", ".env")

PAGES = [
    "/cgi-bin/luci/admin/dashboard",
    "/cgi-bin/luci/admin/status/overview",
    "/cgi-bin/luci/admin/status/routes",
    "/cgi-bin/luci/admin/status/syslog",
    "/cgi-bin/luci/admin/status/dmesg",
    "/cgi-bin/luci/admin/status/iptables",
    "/cgi-bin/luci/admin/network/network",
    "/cgi-bin/luci/admin/network/wireless",
    "/cgi-bin/luci/admin/network/dhcp",
    "/cgi-bin/luci/admin/network/diagnostics",
    "/cgi-bin/luci/admin/network/ntp",
    "/cgi-bin/luci/admin/network/firewall/zones",
    "/cgi-bin/luci/admin/system/system",
    "/cgi-bin/luci/admin/system/admin/password",
    "/cgi-bin/luci/admin/system/admin/dropbear",
    "/cgi-bin/luci/admin/system/admin/sshkeys",
    "/cgi-bin/luci/admin/system/flash",
    "/cgi-bin/luci/admin/system/reboot",
    "/cgi-bin/luci/admin/system/opkg",
]

BAD_TERMS = [
    "Access denied",
    "No page is registered",
    "A session already exist",
    "RPC call has failed",
    "Permission denied",
]


def load_env(path=ENV):
    vals = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, value = line.split("=", 1)
            value = value.strip()
            if value.startswith('"'):
                value = json.loads(value)
            elif value.startswith("'") and value.endswith("'"):
                value = value[1:-1]
            vals[key.strip()] = value
    return vals


def title_of(body):
    match = re.search(r"<title>\s*([^<]+?)\s*</title>", body, re.S)
    return match.group(1).strip().replace("\n", " ") if match else "?"


def main():
    env_path = sys.argv[1] if len(sys.argv) > 1 else ENV
    env = load_env(env_path)
    base = "https://" + env["ROUTER_IP"]

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar),
        urllib.request.HTTPSHandler(context=ctx),
    )

    def get(path, data=None):
        req = urllib.request.Request(base + path, data=data)
        try:
            resp = opener.open(req, timeout=15)
            return resp.status, resp.geturl(), resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            return exc.code, exc.geturl(), exc.read().decode("utf-8", "replace")

    status, _, body = get("/cgi-bin/luci/")
    print(
        "GET  /cgi-bin/luci/ -> %s, login form: %s"
        % (status, 'name="luci_password"' in body)
    )

    data = urllib.parse.urlencode(
        {"luci_username": env["USERNAME"], "luci_password": env["PASSWORD"]}
    ).encode()
    status, url, body = get("/cgi-bin/luci/", data)
    cookies = [c.name for c in jar]
    print("POST /cgi-bin/luci/ -> %s %s, cookies: %s" % (status, url, cookies))
    print("     title: %s" % title_of(body))

    if "sysauth" not in cookies:
        if "A session already exist" in body:
            print("Login blocked by the vendor single-session lock.")
            print("Log out in the browser or restart rpcd, then retry.")
        else:
            print("Login failed; check credentials and the LuCI login state.")
        return 1

    failed = 0
    for path in PAGES:
        status, _, body = get(path)
        flags = [term for term in BAD_TERMS if term.lower() in body.lower()]
        if status != 200 or flags:
            failed += 1
        print(
            "%3d %-4s %-52s %s%s"
            % (
                status,
                "BAD" if flags else "ok",
                path,
                title_of(body)[:45],
                ("  " + ",".join(flags)) if flags else "",
            )
        )

    get("/cgi-bin/luci/admin/logout")
    print("Logged out.")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

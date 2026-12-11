#!/usr/bin/env python3
"""
ubus JSON-RPC client for the AOT5121GX LuCI interface.

so , because the stock admin account is restricted by the vendor ACL list, and
the vendor LuCI rejects any new web login while another ubus session exists.

and because the session created with session.login directly has no LuCI token,
it cannot use the LuCI logout endpoint, and therefore leaves that lock behind.
which prevents any new web login from being accepted. so,

this module authenticates through the LuCI CGI, reuses the resulting sysauth
token for /ubus/ calls, and logs out through LuCI when closed.

That keeps the session table empty so later logins are not blocked by
"A session already exists ..."

lmao, a workaround always exists for everything
"""

import http.cookiejar
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

ENV = os.environ.get("ROUTER_ENV", ".env")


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


class Ubus:
    def __init__(self, env_path=ENV):
        self.env = load_env(env_path)
        self.host = self.env["ROUTER_IP"]
        self.base = "https://" + self.host
        self.url = "http://" + self.host + "/ubus/"
        self.sid = None
        self._jar = http.cookiejar.CookieJar()
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._jar),
            urllib.request.HTTPSHandler(context=ctx),
        )
        self._login()

    def _login(self):
        try:
            self._opener.open(self.base + "/cgi-bin/luci/", timeout=15).read()
        except urllib.error.HTTPError:
            pass

        data = urllib.parse.urlencode(
            {
                "luci_username": self.env["USERNAME"],
                "luci_password": self.env["PASSWORD"],
            }
        ).encode()
        try:
            resp = self._opener.open(
                urllib.request.Request(self.base + "/cgi-bin/luci/", data=data),
                timeout=15,
            )
            body = resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")

        cookie = None
        for item in self._jar:
            if item.name == "sysauth":
                cookie = item.value
                break

        if not cookie:
            if "A session already exist" in body:
                raise RuntimeError(
                    "LuCI login blocked by the vendor single-session lock. "
                    "Log out in the browser, or restart rpcd over SSH, then retry."
                )
            raise RuntimeError(
                "LuCI login failed. Check .env credentials and the router state."
            )

        self.sid = cookie

    def _call(self, obj, method, args=None, session=None):
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "call",
            "params": [session or self.sid, obj, method, args or {}],
        }
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
        result = data.get("result", [None, None])
        self._last_result = result[1] if len(result) > 1 else None
        return result[0], self._last_result

    def call(self, obj, method, args=None):
        return self._call(obj, method, args)

    def close(self):
        if not self.sid:
            return True
        try:
            self._opener.open(
                self.base + "/cgi-bin/luci/admin/logout", timeout=15
            ).read()
        except urllib.error.HTTPError:
            pass
        except Exception:
            pass

        gone = False
        try:
            resp = self._opener.open(
                self.base + "/cgi-bin/luci/admin/dashboard", timeout=15
            )
            body = resp.read().decode("utf-8", "replace")
            gone = 'name="luci_password"' in body
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            gone = 'name="luci_password"' in body
        except Exception:
            gone = False

        self.sid = None
        return gone


if __name__ == "__main__":
    env_path = sys.argv[1] if len(sys.argv) > 1 else ENV
    client = Ubus(env_path)
    try:
        calls = [
            ("system", "info", {}),
            ("luci", "getFeatures", {}),
            ("file", "list", {"path": "/etc/config"}),
            ("uci", "get", {"config": "dropbear"}),
            ("uci", "get", {"config": "system"}),
            ("uci", "get", {"config": "luci"}),
        ]
        for obj, method, args in calls:
            rc, result = client.call(obj, method, args)
            print("\n===== %s.%s rc=%s =====" % (obj, method, rc))
            print(json.dumps(result, indent=1)[:3500])
    finally:
        if not client.close():
            print("Warning: could not log out; restart rpcd to clear the session.")

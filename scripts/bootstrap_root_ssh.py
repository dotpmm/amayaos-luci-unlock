#!/usr/bin/env python3
"""
Bootstrap root SSH access on a stock AOT5121GX through the vendor RPCs.

so , the router exposes a restricted LuCI admin account but no usable
root shell. Dropbear is installed yet disabled, and the admin account has
/bin/false.

but , but , the vendor LuCI still grants the admin session enough ubus
access to change UCI and to call its own password RPC. LMFAO

this script uses that session to set dropbear.<section>.enable=1, commit the
dropbear config, start the service, and set a temporary password for
root through pass.age.set_Password. The new values are the enabled dropbear
instance and the temporary root password

after running it, SSH in as root with the printed password, install an RSA key
in /etc/dropbear/authorized_keys, and rotate the password with chpasswd.

Usage:
    python3 scripts/bootstrap_root_ssh.py
    python3 scripts/bootstrap_root_ssh.py --env ../.env --temp-password '...'
"""

import argparse
import os
import secrets
import string
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ubus import ENV, Ubus  # noqa: E402


def make_password(length=20):
    alphabet = string.ascii_letters + string.digits + "!@#%^*-_"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def find_dropbear_section(client):
    rc, result = client.call("uci", "get", {"config": "dropbear"})
    if rc != 0 or not isinstance(result, dict):
        raise SystemExit("Could not read the dropbear UCI config (rc=%s)." % rc)
    sections = result.get("values", {})
    if not sections:
        raise SystemExit("No dropbear section found.")
    return next(iter(sections)), sections[next(iter(sections))]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", default=ENV)
    parser.add_argument(
        "--temp-password",
        default=None,
        help="temporary root password; generated if omitted",
    )

    args = parser.parse_args()

    password = args.temp_password or make_password()

    client = Ubus(args.env)
    try:
        section, values = find_dropbear_section(client)
        print("dropbear section: %s (enable=%s)" % (section, values.get("enable")))

        if values.get("enable") != "1":
            rc, result = client.call(
                "uci",
                "set",
                {
                    "config": "dropbear",
                    "section": section,
                    "values": {"enable": "1"},
                },
            )
            print("uci.set enable=1: rc=%s %s" % (rc, result))
            rc, result = client.call("uci", "commit", {"config": "dropbear"})
            print("uci.commit dropbear: rc=%s %s" % (rc, result))

        rc, result = client.call(
            "luci",
            "setInitAction",
            {
                "name": "dropbear",
                "action": "start",
            },
        )
        print("luci.setInitAction dropbear start: rc=%s %s" % (rc, result))

        rc, result = client.call(
            "pass.age",
            "set_Password",
            {
                "username": "root",
                "password": password,
                "expiryDays": "90",
                "expiryDaysWarning": "7",
            },
        )
        print("pass.age.set_Password root: rc=%s %s" % (rc, result))
        if rc != 0 or not result or result.get("result") != "0":
            print("Failed to set the root password.")
            return 1

        print("")
        print("SSH in as root with the temporary password:")
        print("  ssh root@%s" % client.env["ROUTER_IP"])
        print("Temporary password: %s" % password)
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())

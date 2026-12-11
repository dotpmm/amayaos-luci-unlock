#!/usr/bin/env python3
"""
unlock the full LuCI ACL set on an Airtel AOT5121GX running amayaOS. :P

the vendor admin account is only granted a partial list of the ACL groups
installed on the device. Status, firewall, opkg, SSH, full UCI access,
and other pages are hidden even though the underlying daemons and ACL files
exist. they thought they could get away with it lmao

and its that /etc/upgrade_rpcd script which regenerates the rpcd login ACLs
on every start or reload, so editing /etc/config/rpcd directly would fix it!

so this script replaces the single FULL_READ= and FULL_WRITE= assignments in
/etc/upgrade_rpcd with the union of the installed ACL groups plus
"unauthenticated" (ig thats ALMOST FULL)

the new value is the full 43-group list, stored in files/acl-groups.txt
and applied to both read and write. It backs up the original, validates
the result with sh -n, installs it, restarts rpcd, and checks that the
regenerated admin ACL contains every group and allow-full-uci-access.

Usage:
    python3 scripts/unlock_amayaos.py --host 192.168.1.1 --key ./airtel_rsa

this requires root SSH access to the router, so you better finish bootstrapping (i.e. run ./bootstrap_root_ssh.py)
"""

import argparse
import difflib
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_GROUPS = ROOT / "files" / "acl-groups.txt"
REMOTE_SCRIPT = "/etc/upgrade_rpcd"


def run(cmd, input_text=None, check=True):
    print("+ " + " ".join(cmd))
    return subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        check=check,
    )


def ssh_cmd(args):
    return [
        "ssh",
        "-i",
        args.key,
        "-p",
        str(args.port),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "UserKnownHostsFile=%s" % args.known_hosts,
        "%s@%s" % (args.user, args.host),
    ]


def scp_cmd(args):
    return [
        "scp",
        "-i",
        args.key,
        "-P",
        str(args.port),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "UserKnownHostsFile=%s" % args.known_hosts,
    ]


def remote(args, command, check=True):
    return run(ssh_cmd(args) + [command], check=check)


def load_groups(path):
    groups = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            groups.append(line)
    if "unauthenticated" not in groups:
        groups.append("unauthenticated")
    return groups


def patch_script(text, groups):
    full = " ".join(groups)
    patched, read_count = re.subn(
        r'(?m)^FULL_READ="[^"]*"[ \t]*$',
        'FULL_READ="%s"' % full,
        text,
    )
    patched, write_count = re.subn(
        r'(?m)^FULL_WRITE="[^"]*"[ \t]*$',
        'FULL_WRITE="%s"' % full,
        patched,
    )
    if read_count != 1 or write_count != 1:
        raise SystemExit(
            "Expected one FULL_READ and one FULL_WRITE line in %s; "
            "found %d and %d. Refusing to patch."
            % (REMOTE_SCRIPT, read_count, write_count)
        )
    return patched


def main():
    parser = argparse.ArgumentParser(
        description="Apply the full LuCI ACL patch to an AOT5121GX (amayaOS)."
    )
    parser.add_argument("--host", default=os.environ.get("ROUTER_HOST", "192.168.1.1"))
    parser.add_argument("--user", default="root")
    parser.add_argument(
        "--key",
        default=os.environ.get("ROUTER_KEY", os.path.expanduser("~/.ssh/id_rsa")),
    )
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument(
        "--known-hosts", default=os.path.expanduser("~/.ssh/known_hosts")
    )
    parser.add_argument("--groups-file", default=str(DEFAULT_GROUPS))
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the diff and exit without changing the router",
    )
    args = parser.parse_args()

    if not os.path.exists(args.key):
        raise SystemExit("SSH key not found: %s" % args.key)
    groups = load_groups(args.groups_file)
    print("ACL groups: %d (including unauthenticated)" % len(groups))

    result = remote(args, "cat %s" % REMOTE_SCRIPT, check=False)
    if result.returncode != 0:
        raise SystemExit(
            "Could not read %s over SSH:\n%s" % (REMOTE_SCRIPT, result.stderr.strip())
        )

    original = result.stdout
    patched = patch_script(original, groups)
    diff = "".join(
        difflib.unified_diff(
            original.splitlines(True),
            patched.splitlines(True),
            fromfile="a" + REMOTE_SCRIPT,
            tofile="b" + REMOTE_SCRIPT,
        )
    )
    print(diff)

    if args.dry_run:
        print("Dry run: no changes made.")
        return 0

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = "%s.bak.%s" % (REMOTE_SCRIPT, stamp)
    remote(args, "cp -a %s %s && echo backup=%s" % (REMOTE_SCRIPT, backup, backup))

    with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8") as fh:
        fh.write(patched)
        local_path = fh.name
    try:
        run(
            scp_cmd(args)
            + [
                local_path,
                "%s@%s:%s.new" % (args.user, args.host, REMOTE_SCRIPT),
            ]
        )
        remote(
            args,
            "sh -n %s.new && chmod 755 %s.new && mv %s.new %s"
            % (REMOTE_SCRIPT, REMOTE_SCRIPT, REMOTE_SCRIPT, REMOTE_SCRIPT),
        )
    finally:
        os.unlink(local_path)

    remote(args, "/etc/init.d/rpcd restart")
    time.sleep(2)

    read_count = int(remote(args, "uci get rpcd.@login[0].read | wc -w").stdout.strip())
    write_count = int(
        remote(args, "uci get rpcd.@login[0].write | wc -w").stdout.strip()
    )
    allow_full = int(
        remote(
            args, "uci get rpcd.@login[0].read | grep -c allow-full-uci-access || true"
        ).stdout.strip()
        or "0"
    )
    sessions = remote(
        args, "ubus call session listSession 2>/dev/null || true"
    ).stdout.strip()

    print("admin read groups:  %d" % read_count)
    print("admin write groups: %d" % write_count)
    print("allow-full-uci-access present: %s" % ("yes" if allow_full else "no"))
    print("sessions after restart: %s" % (sessions or "(empty)"))

    if read_count < len(groups) or write_count < len(groups):
        print("Warning: the regenerated ACL list is shorter than expected.")
        return 1
    if not allow_full:
        print("Warning: allow-full-uci-access is missing from the admin read ACL.")
        return 1
    print(
        "Done. Log in at https://%s/cgi-bin/luci/ with the admin password." % args.host
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

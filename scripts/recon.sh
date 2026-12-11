#!/bin/sh
# Read-only inventory of an OpenWrt/amayaOS AOT5121GX.
#
# this is to backup the device configuration, before making any changes
#
# Run it over SSH as root:
#   ssh root@192.168.1.1 'sh -s' < scripts/recon.sh > recon.txt

echo "=== id ==="; id
echo "=== uname ==="; uname -a
echo "=== release ==="; cat /etc/openwrt_release 2>/dev/null; cat /etc/openwrt_version 2>/dev/null; cat /proc/version
echo "=== board ==="; cat /tmp/sysinfo/board_name 2>/dev/null; cat /etc/board.json 2>/dev/null | head -60
echo "=== passwd ==="; cat /etc/passwd
echo "=== group ==="; cat /etc/group
echo "=== shadow (redacted) ==="; sed -E 's/^([^:]+):[^:]*:/\1:<redacted>:/' /etc/shadow
echo "=== dropbear init ==="; cat /etc/init.d/dropbear
echo "=== dropbear config ==="; uci show dropbear
echo "=== dropbear dir ==="; ls -la /etc/dropbear/ 2>/dev/null; cat /etc/dropbear/authorized_keys 2>/dev/null
echo "=== rc.local ==="; cat /etc/rc.local 2>/dev/null
echo "=== rc.d ==="; ls -la /etc/rc.d/ | grep -E 'dropbear|rpcd|zerotouch|cwmp|uhttpd|network|firewall|users|pass'
echo "=== processes ==="; ps w | head -100
echo "=== df ==="; df -h
echo "=== ip ==="; ip -br addr; echo; ip route
echo "=== rpcd config ==="; uci show rpcd
echo "=== acl files ==="; ls -la /usr/share/rpcd/acl.d
echo "=== menu files ==="; ls -la /usr/share/luci/menu.d
echo "=== users config ==="; uci show users
echo "=== password config (keys only) ==="; uci show password | sed -E "s/(pass[0-9]*=).*/\1<redacted>/"
echo "=== zerotouch init ==="; cat /etc/init.d/zerotouch 2>/dev/null | head -120
echo "=== zerotouch config ==="; uci show zerotouch
echo "=== cwmp config ==="; uci show cwmp
echo "=== crontabs ==="; cat /etc/crontabs/root 2>/dev/null; echo; ls -la /etc/crontabs 2>/dev/null
echo "=== log tail ==="; logread 2>/dev/null | tail -40
echo "=== overlay ==="; mount | grep -E 'overlay|rootfs|/etc'

# Airtel AOT5121GX amayaOS LuCI unlock

The AOT5121GX ships a LuCI web interface that only exposes a fraction of the
installed administration pages. The router is OpenWrt-based and the ACL data
for firewall, opkg, status, SSH, full UCI access, and other modules is already
present, but the vendor admin account is not granted those groups.

This repository unlocks the full LuCI menu on a device you own. It changes
only the ACL generator behind the web login. Network, firewall, PPPoE, and WAN
configuration are not modified, and internet connectivity is unaffected.

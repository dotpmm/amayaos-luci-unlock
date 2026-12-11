# Airtel AOT5121GX amayaOS LuCI unlock

This project restores the LuCI administration access Airtel hid on the AOT5121GX.

The router already has the Linux services, LuCI pages, and ACL groups installed; Airtel restricted what the admin account could reach by leaving those permissions out of its ACL lists. And turns out, their “reset password” path does more than it says on the tin: its LuCI session can call the password RPC, so we use it to set a temporary root password and enable Dropbear, lmao. Once we’re in Linux over SSH as root, we fix the script that keeps stripping those ACL permissions, then log into LuCI and bring the hidden admin pages back. Airtel hid the permissions, not the features. Really NOT smart LOL!!!!

## Device and firmware

| Item          | Tested setup                                 |
| ------------- | -------------------------------------------- |
| Router        | Airtel AOT5121GX                             |
| Board         | `econet,en7523`                              |
| Firmware      | OpenWrt 21.02.1 `r16325-88151b8303`, amayaOS |
| Web interface | LuCI with the Argon theme                    |
| LAN address   | `192.168.1.1`                                |
| WAN           | PPPoE on `pon.100`                           |
| Dropbear      | 2020.81, RSA keys only                       |
| ACL groups    | 43 installed groups, plus `unauthenticated`  |

## Before and after

<table>
  <tr>
    <th width="50%">Before</th>
    <th width="50%">After</th>
  </tr>
  <tr>
    <td width="50%"><img src="images/before.webp" alt="Restricted LuCI router-password page" width="100%"></td>
    <td width="50%"><img src="images/Screenshot From 2026-12-12 00-09-43~2.jpg" alt="Unlocked LuCI dashboard with Status, System, Services, and Network sections" width="100%"></td>
  </tr>
</table>

For more screenshots, check the [`images/`](images/) folder.

## Procedure

The work has two stages: bootstrap root SSH through the vendor RPCs, then update the ACL generator over SSH.

### 1.1. Prepare credentials

Copy the example environment file and fill in `ROUTER_IP`, `USERNAME`, and `PASSWORD` with the router's LAN address and current admin web credentials:

```sh
cp env.example .env
```

### 1.2. Bootstrap root SSH

Run the bootstrap script. It enables Dropbear, starts it, and sets a temporary Linux password for `root` through the vendor `pass.age.set_Password` RPC. The script prints the generated password (or uses the one supplied with `--temp-password`). Change it later if you want to

```sh
python3 scripts/bootstrap_root_ssh.py
```

The Linux `admin` account has `/bin/false`, so connect as `root`:

```sh
ssh root@192.168.1.1
```

Dropbear on this firmware does not support ed25519 keys. Create an RSA key and install it:

```sh
ssh-keygen -t rsa -b 3072 -f airtel_rsa -N ''
cat airtel_rsa.pub | ssh root@192.168.1.1 '
  mkdir -p /root/.ssh /etc/dropbear
  chmod 700 /root/.ssh
  cat > /etc/dropbear/authorized_keys
  chmod 600 /etc/dropbear/authorized_keys
  cp /etc/dropbear/authorized_keys /root/.ssh/authorized_keys
  chmod 600 /root/.ssh/authorized_keys
'
ssh -i airtel_rsa root@192.168.1.1 'id; uname -a'
```

Rotate the temporary password:

```sh
printf 'root:%s\n' 'REPLACE_WITH_STRONG_PASSWORD' |
  ssh -i airtel_rsa root@192.168.1.1 'chpasswd'
```

### 2.1. Apply the ACL patch

Run the unlock script from the repository root. It replaces the `FULL_READ` and `FULL_WRITE` assignments in `/etc/upgrade_rpcd` with the groups listed in `files/acl-groups.txt` plus `unauthenticated`:

```sh
python3 scripts/unlock_amayaos.py \
  --host 192.168.1.1 \
  --key ./airtel_rsa
```

The script backs up the original file to `/etc/upgrade_rpcd.bak.<timestamp>`, uploads and validates the replacement with `sh -n`, installs it, restarts rpcd, and checks the regenerated ACL list for `allow-full-uci-access`.

After rpcd restarts, log in to the web interface with the admin account and check the newly available pages:

```text
https://192.168.1.1/cgi-bin/luci/
```

The certificate is self-signed, so the browser warning is expected. To verify the unlock automatically, you can run the optional LuCI probe. It uses the credentials in `.env` to log in, request several admin pages, report any access errors, and log out:

```sh
python3 scripts/luci_probe.py
```

## Persistence and license

The ACL change lives in the router's writable overlay and is regenerated when rpcd starts, so it survives ordinary reboots. But, sadly, it only lasts until a factory reset: one factory reset wipes the overlay, restores Airtel's original restricted setup, and disables the unlock.

This project is released under the MIT License. See `LICENSE`.

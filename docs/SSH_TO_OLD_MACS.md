# SSH from a modern Mac into an old PowerPC Mac (Tiger and friends)

Mac OS X 10.3–10.5 ship OpenSSH 3.x–5.x. A current Mac (OpenSSH 9/10) refuses to talk to them by default, because the old server only offers algorithms that modern clients have disabled:

| | Old server (Tiger: OpenSSH 4.x) offers | Modern client default |
|---|---|---|
| Host key | `ssh-rsa` (RSA + SHA-1), `ssh-dss` | `ssh-ed25519`, ECDSA, `rsa-sha2-*` |
| Key exchange | `diffie-hellman-group-exchange-sha1`, `diffie-hellman-group14-sha1`, `diffie-hellman-group1-sha1` | curve25519, sntrup/mlkem, SHA-2 groups |
| User keys | RSA (SHA-1 signatures), DSA | ed25519, ECDSA, `rsa-sha2-*` |

Symptoms: `no matching host key type found. Their offer: ssh-rsa,ssh-dss`, or `no matching key exchange method found`.

The fix is to re-enable the old algorithms **for that one host only**, in `~/.ssh/config`. Everything else keeps modern defaults. DSA can't be used at all: OpenSSH 10 removed it, so use the old Mac's RSA host key and an RSA user key.

## 1. On the old Mac

- **Enable the server:** System Preferences → Sharing → **Remote Login**.
- **Give it an address.** For a direct Ethernet cable, set both machines manually to the same small subnet, e.g. old Mac `10.77.0.2`, modern Mac `10.77.0.1`, mask `255.255.255.0`, no router.
  - Old Mac, permanently: System Preferences → Network → Built-in Ethernet → Configure IPv4: Manually.
  - Old Mac, until reboot: `sudo ifconfig en0 10.77.0.2 netmask 255.255.255.0 alias`
  - Modern Mac: System Settings → Network → (your Ethernet adapter) → Details → TCP/IP → Manually. Or `sudo networksetup -setmanual "<adapter name>" 10.77.0.1 255.255.255.0` (`networksetup -listallhardwareports` lists the names).

Most modern USB/Thunderbolt Ethernet adapters do auto-MDIX, so an ordinary cable works without a switch.

## 2. On the modern Mac

Make an RSA key used only for old Macs (they can't verify ed25519 or ECDSA):

```bash
ssh-keygen -t rsa -b 3072 -f ~/.ssh/oldmac_rsa -C oldmac
```

Add a host block to `~/.ssh/config` (replace the user name):

```
Host ibook
    HostName 10.77.0.2
    User <short user name on the old Mac>
    IdentityFile ~/.ssh/oldmac_rsa
    IdentitiesOnly yes
    HostKeyAlgorithms +ssh-rsa
    PubkeyAcceptedAlgorithms +ssh-rsa
    KexAlgorithms +diffie-hellman-group14-sha1,diffie-hellman-group-exchange-sha1,diffie-hellman-group1-sha1
```

- `+` *adds* the old algorithms to the defaults for this host; it doesn't change any other host.
- `IdentitiesOnly yes` offers only this key to the old Mac, never your everyday keys.
- Connect by the alias (`ssh ibook`). Connecting by `user@10.77.0.2` skips the block and fails with the error above.

Install the key (asks for the old Mac's password once), then log in:

```bash
ssh-copy-id -i ~/.ssh/oldmac_rsa.pub ibook
```
```bash
ssh ibook
```

Without a config block, pass the same options on the command line:

```bash
ssh -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa -o KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group-exchange-sha1,diffie-hellman-group1-sha1 -i ~/.ssh/oldmac_rsa <user>@10.77.0.2
```

## 3. Running scripts without copying them over

Pipe a local script into the old Mac's shell:

```bash
ssh ibook 'sh -s' < out/ibook_scripts/xga_check.sh
```

Copying files: `scp` in OpenSSH 9+ uses the SFTP protocol by default, which Tiger's server supports. If it fails, add `-O` for the legacy protocol: `scp -O file ibook:`.

## Security notes

- This doesn't weaken the modern Mac: the old algorithms apply only inside `Host ibook`, and the key is used for nothing else.
- The **old Mac's** SSH server is ~20 years old and has known vulnerabilities. Use it on a direct cable or a trusted LAN only, never exposed to the internet, and turn Remote Login off when you're done.
- To undo: delete the `Host ibook` block and `~/.ssh/oldmac_rsa*`, and remove the line from the old Mac's `~/.ssh/authorized_keys`.

## Troubleshooting

- `ssh -v ibook` shows each side's algorithm offers; whatever the server lists under "Their offer" is what you need to `+`-add.
- `Could not resolve hostname ibook`: the `Host ibook` block isn't in `~/.ssh/config`.
- `Permission denied (publickey,…)` after installing the key: on the old Mac, `chmod 700 ~/.ssh; chmod 600 ~/.ssh/authorized_keys`, and make sure the home folder isn't group-writable (sshd's StrictModes).
- No link light: single-user mode doesn't bring the Ethernet interface up; boot normally.

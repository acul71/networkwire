# SP5 — TUN/TAP

**Status:** deferred  
**Depends on:** SP1, SP2, SP9

## Problem

Apps that cannot retarget `127.0.0.1:<port>` need a virtual NIC (ping, Samba, some browsers/legacy stacks).

## Adds

- `/dev/net/tun` (L3) and optionally `tap` (L2)
- Length-prefixed IP/Ethernet frames over libp2p streams
- Linux-first privilege docs (`CAP_NET_ADMIN`)

## Entry criteria

- Strong SP9 AuthZ; clear ops story

## Exit criteria

- `ping` or Samba across peers
- Documented security/privilege requirements

## Caution

Userspace Python TUN is for flexibility labs, not multi-gigabit VPN replacement.

# Connect modes (SP2)

| Mode | mDNS | Relay reserve | Dial path |
|---|---|---|---|
| `manual` | flag-controlled | flag / `--relay` | explicit `nwctl dial` |
| `lan` | on | off | direct / mDNS |
| `relay` | off | on if `--relay` set | always via `/p2p-circuit` when possible |
| `auto` | on | on if `--relay` set | mDNS window then escalate to relay (DCUtR may upgrade) |

```bash
networkwired --connect-mode lan
networkwired --connect-mode auto --relay /ip4/RELAY/tcp/4001/p2p/PEER
networkwired --role relay --listen /ip4/0.0.0.0/tcp/4001
```

Topology: peers publish JSON descriptors on GossipSub topic `/networkwire/topology/v1`.  
`nwctl find-ports --name llama-api --remote-only` searches the local cache.

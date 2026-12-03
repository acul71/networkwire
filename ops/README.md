# Private ops (local only)

Committed:

- [`private.env.example`](private.env.example) — placeholder env vars
- Public checklist: [`../doc/ops-wan-lab.md`](../doc/ops-wan-lab.md)

Gitignored (create locally, never push):

```bash
cp private.env.example private.env
# optional annotated notes:
cp ../doc/ops-wan-lab.md private.md
```

- `private.env` — real hosts / PeerIDs / multiaddrs
- `private.md` — your filled-in run notes
- `keys/` — optional key material if you store it here

# 10 — AuthZ / ACL (SP9)

Port ACL denies an unauthorized link path, then allows the real peer; audit records actions; topology sign/verify works.

## Sketch

```mermaid
sequenceDiagram
  participant PeerA as peer-a
  participant PeerB as peer-b
  participant ACL as port ACL
  participant Audit as audit log
  participant Curl as curl
  Note over ACL: ACL configured on expose
  Curl->>PeerA: link via unauthorized path
  ACL-->>Curl: deny HTTP not 200
  Audit->>Audit: record deny event
  PeerA->>PeerB: dial authorized peer
  PeerA->>PeerA: link allowed splice
  Curl->>PeerA: GET
  ACL-->>Curl: allow HTTP 200
  Audit->>Audit: record allow event
  PeerA->>PeerA: topology sign then verify
```

Canonical source: [`demo/_diagrams/10-authz-acl.md`](../_diagrams/10-authz-acl.md).

## Run

```bash
./demo/10-authz-acl/run.sh
```

## Expected output

```text
demo: 10-authz-acl
result: PASS
deny_http: 000            # not 200
allow_http: 200
audit_deny_link: True
audit_acl_set: True
sign_verify: True
claim: ACL denies unauthorized link path; allow restores HTTP 200; audit+sign ok
```

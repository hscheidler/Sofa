---
schema: 1
id: sofa-epq2wvcu5yjrrpjl
title: Refuse file creation on a checkout that is not the running Sofa instance
type: chore
created: '2026-12-12T21:58:26Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-h332nabiyeb37cvn
- type: blocks
  target: sofa-qufr73idkrwfees5
attachments: []
---

Observed

Sofa's store lives with the project (.sofa/issues/*.md + *.state.json, .sofa/memory/*.md), versioned with the
repository. So two checkouts of the same project each hold a store, and the live controller runs from exactly
one of them (here the container at /mnt/fast/Sofa), while the operator's checkout (the host at D:\Project\Sofa)
is a different store. sofa file and any other mutating operator command writes into whatever project it is
pointed at, with no idea whether a controller actually serves that store.

This already bit us: two issues were filed from the host checkout, landed in the host's .sofa/issues, and were
never seen by the live pipeline; they had to be imported by hand. The failure is silent — the command prints a
new id and exits 0, and nothing runs.

Expected

sofa file (and every mutating operator command) determines whether the target project is the one a Sofa
controller is actually running from, and refuses with a clear, actionable error when it is not — or when no
controller serves it at all — instead of writing into a store nothing will ever process.

That needs a way to know where Sofa is running. A machine/instance registry keyed by the project's canonical
path (the same key state_dir already uses) that records the live controller's identity and a liveness marker
(host, pid, boot time, refreshed by the controller) is enough: a command on any checkout can then ask "is this
the live store, and if not, where is it?". A stale marker must be detected (host down, pid gone) so a dead
instance does not block filing forever; a machine with no running Sofa for the project reports that plainly.

Gap

An operator action can silently target the wrong store, the issue is never processed, and the only signal is
that nothing happens. The command knows the target path; it has no way to know whether Sofa is running there.

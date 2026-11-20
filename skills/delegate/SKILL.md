---
name: delegate
description: Show or set the delegation of a Spec Growth Engine project -- the switch that says whether the reviewer may accept a narrow kind of HARD contract change in the user's place. Only the user turns it on or off.
argument-hint: "[on | off]   (nothing: show how it stands)"
disable-model-invocation: true
---

# The delegation: who accepts a HARD change

This switch is the user's (H's). You are running it because they typed
`/sge:delegate` themselves -- that is their act, and the only way it is set from
here. Never turn it on or off on your own judgment: not to get a run started,
not because an unsupervised run asks for it.

The engine is one command. Wherever this text says `sge`, run:

```sh
"${CLAUDE_PLUGIN_ROOT}/bin/sge"
```

`$ARGUMENTS` is `on`, `off`, or empty. Anything else: say what the three forms
are and do nothing.

```text
(empty)   sge delegate .          show how it stands
on        sge delegate . on       H' may accept, in its scope
off       sge delegate . off      every HARD change waits for the user
```

It is recorded under the user's login name, in the project's audit log. Report
the engine's line as it printed it, and then, in two or three sentences, what
the state means:

- **off** (the default): every HARD change -- a changed promise that others rely
  on -- waits for the user. `/sge:decide` puts each one in front of them.
- **on**: the reviewer may accept ONE narrow kind itself: a breaking change to a
  component's contract, once the engine finds the node and every consumer
  tested after it. Each such acceptance still waits for the user's review --
  confirm or overrule, in `/sge:decide`. Zones (`protected: true`), containers
  and `ARCHITECTURE.md` stay theirs whatever the switch says.

When it is on, add that `/sge:run unsupervised` is now possible: between rounds
the reviewer then also answers decision requests in their place, each as an ADR
that waits for their review. Do not start a run yourself.

---
name: show
description: Open the Spec Growth Engine cockpit on the project -- a window with the node tree and graph, every spec, the gate's report and what waits for the user's decision. Use when the user wants to see the project's structure, look at the nodes, or keep an overview beside a run.
---

# Show the project

The cockpit is a window on the user's own machine. It shows a project and is
where they can decide what is theirs (Requests); it calls no model and starts no
run -- the work stays in this harness.

```sh
"${CLAUDE_PLUGIN_ROOT}/bin/sge-show" .
```

It returns at once; the window opens in the background. Tell the user:

- **Tree...** shows the node graph; a double-click opens a node's spec.
- **Requests** lists what waits for their decision -- the same items
  `/sge:decide` goes through.
- **Open > Reload** shows what a round changed: the window does not follow the
  files by itself.

It needs a display. In a remote or cloud session there is none: say so, and
offer the text view instead -- `"${CLAUDE_PLUGIN_ROOT}/bin/sge" pending .` for
what waits, `... validate .` for the structure.

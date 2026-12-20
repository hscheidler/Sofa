# Use Sofa in Chufu

In Bash inside the Linux devcontainer:

```bash
unset -f sofa 2>/dev/null       # only if an older experiment defined a shell function
cd /workspaces/b-tree
sofa init .
sofa import-chufu-todo .        # optional; unchanged entries are reused
sofa status .
sofa launch .
```

`init` proposes the **Chufu intake and planning** workflow in this checkout.
Confirm the local OpenAI-compatible API base (default
`http://host.docker.internal:8080/v1`), pick a model from its `/models`
inventory, and confirm the decision owner and step timeout. Discovery sends neither an API key
nor issue text. `launch`, not `init`, authorizes processing with the saved
binding. No separate gateway virtualenv or manual ledger setup is
needed. To select this workflow in another project or change a model, use
`sofa init . --workflow chufu`. For a database without model work, use
`sofa init . --workflow none`.

The planner takes imported `sofa:q-internal-issues` directly through the
Chufu planning graphs; no relabelling
is necessary. Steps request concise answers; OpenCode and the local model
handle response length. Sofa records actual usage and local traces. To replace
a token cap saved by an older wizard, rerun `sofa init . --workflow chufu`. Defects needing
reproduction evidence wait. Planning can produce implementation tasks; it does
**not** enable code delivery or an unapproved hosted model.

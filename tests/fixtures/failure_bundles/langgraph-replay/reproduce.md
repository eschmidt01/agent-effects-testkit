# Reproduce this Agent Effects failure

Registered reproducer: `agent-effects.langgraph.refund/naive/v1`

Verify the bundle. The final command runs installed code in your test environment.

```bash
agent-effects bundle verify .
agent-effects reproduce --dry-run .
agent-effects reproduce .
```

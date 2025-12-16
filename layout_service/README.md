# Layout Service

This directory contains a tiny Node.js worker wrapping [`elkjs`](https://github.com/kieler/elkjs) for graph layout. The Python backend shells out to this script when available and falls back to a deterministic grid layout otherwise.

## Usage

```bash
npm install
node elk_worker.js < graph.json > layout.json
```

`graph.json` is expected to contain two arrays:

```json
{
  "nodes": [{ "id": "A" }, { "id": "B" }],
  "edges": [{ "from": "A", "to": "B" }]
}
```

The worker emits an ELK-formatted graph with absolute coordinates. When `elkjs` is not installed the worker simply echoes the input graph.

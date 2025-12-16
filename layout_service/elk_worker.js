#!/usr/bin/env node
// Minimal ELK wrapper for PIDWorkbench layouts.
const fs = require('fs');

async function readStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString('utf8');
}

(async () => {
  const raw = await readStdin();
  const payload = raw ? JSON.parse(raw) : { nodes: [], edges: [] };
  let elk;
  try {
    elk = new (require('elkjs').ELK)();
  } catch (err) {
    console.error('elkjs not available, returning input graph');
    process.stdout.write(JSON.stringify({ nodes: payload.nodes, edges: payload.edges }, null, 2));
    return;
  }

  const graph = {
    id: 'root',
    layoutOptions: {
      'elk.algorithm': 'layered',
      'elk.direction': 'RIGHT',
      'elk.spacing.nodeNode': '40',
    },
    children: payload.nodes.map((node) => ({
      id: node.id || node.name,
      width: node.width || 40,
      height: node.height || 20,
      labels: [{ text: node.label || node.id }],
    })),
    edges: payload.edges.map((edge) => ({
      id: edge.id || `${edge.from}-${edge.to}`,
      sources: [edge.from],
      targets: [edge.to],
    })),
  };

  try {
    const result = await elk.layout(graph);
    process.stdout.write(JSON.stringify(result, null, 2));
  } catch (err) {
    console.error(`ELK layout failed: ${err.message}`);
    process.stdout.write(JSON.stringify({ nodes: payload.nodes, edges: payload.edges }, null, 2));
  }
})();

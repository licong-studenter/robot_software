import type { StudioEdge, StudioNode } from '../types';

export function buildRosGraphDocument(
  nodes: StudioNode[],
  edges: StudioEdge[],
  name = 'project_application',
) {
  return {
    version: 1,
    name,
    nodes: nodes.map((node) => ({
      id: node.id,
      type: node.data.nodeType,
      label: node.data.label,
      position: node.position,
      params: node.data.params,
    })),
    edges: edges.map((edge) => ({
      id: edge.id,
      from: edge.source,
      to: edge.target,
      kind: 'topic',
    })),
  };
}

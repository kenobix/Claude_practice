from kata import Node


def backward(root):
    ordered = []
    seen = set()
    pending = [(root, False)]
    while pending:
        node, expanded = pending.pop()
        if expanded:
            ordered.append(node)
        elif node not in seen:
            seen.add(node)
            pending.append((node, True))
            pending.extend((operand, False) for operand, _ in node.edges)

    gradients = {root: 1.0}
    for node in reversed(ordered):
        for operand, local in node.edges:
            gradients[operand] = gradients.get(operand, 0) + gradients[node] * local
    return gradients

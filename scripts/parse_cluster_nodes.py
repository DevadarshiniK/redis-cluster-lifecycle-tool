#!/usr/bin/env python3
import json
import sys


def parse_cluster_nodes(raw):
    id_to_addr = {}
    raw_nodes = []

    for line in raw.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        fields = line.split()
        node_id = fields[0]
        addr = fields[1].split('@')[0]
        id_to_addr[node_id] = addr
        raw_nodes.append((node_id, addr, fields))

    nodes = []
    for node_id, addr, fields in raw_nodes:
        ip, port = addr.rsplit(':', 1)
        flags = fields[2]
        master_id = fields[3]
        role = 'replica' if 'slave' in flags else 'master'
        slots = ' '.join(fields[8:]) if len(fields) > 8 and role == 'master' else ''
        master_addr = id_to_addr.get(master_id, '') if role == 'replica' else ''
        nodes.append({
            'id': node_id,
            'ip': ip,
            'port': port,
            'role': role,
            'slots': slots,
            'master_id': master_id,
            'master_addr': master_addr,
        })
    return nodes


def main():
    raw = sys.stdin.read()
    nodes = parse_cluster_nodes(raw)
    print(json.dumps(nodes))


if __name__ == '__main__':
    main()

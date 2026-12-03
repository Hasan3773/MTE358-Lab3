#!/usr/bin/env python3
# ──────────────────────────────────────────────────────────────────────────────
# task2_dijkstra.py — Task 2: Multi-Router Topology & Dijkstra Link-State Routing
#
# What you need to implement:
#   1. WeightedMeshTopo.build(): Build the 5-router, 3-host Mininet mesh topology
#      using the exact link and interface specifications from Section 5.4.
#   2. compute_routing_table(src_router): Implement Dijkstra's shortest-path algorithm
#      over the router graph to compute the next-hop IP, egress interface, and total
#      cost to reach each host subnet (10.0.1.0/24, 10.0.2.0/24, 10.0.3.0/24).
#      Break equal-cost ties deterministically by selecting the path whose first-hop
#      neighbor router name is lexicographically smaller.
#   3. install_routes(net, all_tables): Configure IP addresses on all interfaces,
#      enable Linux kernel forwarding on r1..r5, set host default gateways, and
#      install the calculated non-direct routes into each router's kernel table.
#
# Mandatory Output Format:
#   When invoked with '--print-tables', this script must output exactly 15 lines
#   (3 lines per router for r1..r5 in sorted order, sorted by destination subnet):
#   [ROUTE] router=<router_name> dst=<subnet_cidr> nh=<next_hop_ip> iface=<egress_iface> cost=<total_cost>
# ──────────────────────────────────────────────────────────────────────────────

import sys, os, heapq
from mininet.net import Mininet
from mininet.topo import Topo
from mininet.link import TCLink
from mininet.log import setLogLevel
import subprocess

# ── Network Specification (from Lab Manual Section 5.4) ───────────────────────
ROUTERS = ['r1', 'r2', 'r3', 'r4', 'r5']
HOSTS   = ['h1', 'h2', 'h3']

# Router graph adjacency with link costs: router -> list of (neighbor, link_cost)
ADJ = {
    'r1': [('r2', 2), ('r3', 1), ('r5', 5)],
    'r2': [('r1', 2), ('r4', 2)],
    'r3': [('r1', 1), ('r4', 1)],
    'r4': [('r2', 2), ('r3', 1), ('r5', 1)],
    'r5': [('r1', 5), ('r4', 1)],
}

# Link details from router to neighbor: (egress_iface, neighbor_ip)
LINK_DETAILS = {
    ('r1', 'r2'): ('r1-eth1', '10.0.12.2'),
    ('r1', 'r3'): ('r1-eth2', '10.0.13.2'),
    ('r1', 'r5'): ('r1-eth3', '10.0.15.2'),
    ('r2', 'r1'): ('r2-eth1', '10.0.12.1'),
    ('r2', 'r4'): ('r2-eth2', '10.0.24.2'),
    ('r3', 'r1'): ('r3-eth1', '10.0.13.1'),
    ('r3', 'r4'): ('r3-eth2', '10.0.34.2'),
    ('r4', 'r2'): ('r4-eth1', '10.0.24.1'),
    ('r4', 'r3'): ('r4-eth2', '10.0.34.1'),
    ('r4', 'r5'): ('r4-eth3', '10.0.45.2'),
    ('r5', 'r1'): ('r5-eth1', '10.0.15.1'),
    ('r5', 'r4'): ('r5-eth2', '10.0.45.1'),
}

# Host subnets and their gateway attachments:
# subnet -> (gateway_router, gateway_iface, gateway_ip, host_name, host_ip)
HOST_SUBNETS = {
    '10.0.1.0/24': ('r1', 'r1-eth0', '10.0.1.254', 'h1', '10.0.1.1'),
    '10.0.2.0/24': ('r4', 'r4-eth0', '10.0.2.254', 'h2', '10.0.2.1'),
    '10.0.3.0/24': ('r5', 'r5-eth0', '10.0.3.254', 'h3', '10.0.3.1'),
}

# Interface IP addresses to configure on nodes:
INTERFACE_IPS = {
    'r1': {'r1-eth0': '10.0.1.254/24', 'r1-eth1': '10.0.12.1/30', 'r1-eth2': '10.0.13.1/30', 'r1-eth3': '10.0.15.1/30'},
    'r2': {'r2-eth1': '10.0.12.2/30', 'r2-eth2': '10.0.24.1/30'},
    'r3': {'r3-eth1': '10.0.13.2/30', 'r3-eth2': '10.0.34.1/30'},
    'r4': {'r4-eth0': '10.0.2.254/24', 'r4-eth1': '10.0.24.2/30', 'r4-eth2': '10.0.34.2/30', 'r4-eth3': '10.0.45.1/30'},
    'r5': {'r5-eth0': '10.0.3.254/24', 'r5-eth1': '10.0.15.2/30', 'r5-eth2': '10.0.45.2/30'},
    'h1': {'h1-eth0': '10.0.1.1/24'},
    'h2': {'h2-eth0': '10.0.2.1/24'},
    'h3': {'h3-eth0': '10.0.3.1/24'},
}


class WeightedMeshTopo(Topo):
    """
    5-router, 3-host Mininet mesh topology with weighted point-to-point links.
    """
    def build(self):
        # TODO: 1. Add hosts h1..h3 using self.addHost(...)
        self.addHost('h1',ip='10.0.1.1/24')
        self.addHost('h2', ip='10.0.2.1/24')
        self.addHost('h3', ip='10.0.3.1/24')

        # TODO: 2. Add routers r1..r5 using self.addHost(...)
        self.addHost('r1', ip=None)
        self.addHost('r2', ip=None)
        self.addHost('r3', ip=None)
        self.addHost('r4', ip=None)
        self.addHost('r5', ip=None)

        # TODO: 3. Add host-to-gateway links with specific interface names:
        #          - h1 <-> r1: h1-eth0 <-> r1-eth0
        #          - h2 <-> r4: h2-eth0 <-> r4-eth0
        #          - h3 <-> r5: h3-eth0 <-> r5-eth0
        self.addLink('h1', 'r1', intfName2='r1-eth0', params2={'ip':'10.0.1.254/24'})
        self.addLink('h2', 'r4', intfName2='r4-eth0', params2={'ip':'10.0.2.254/24'})
        self.addLink('h3', 'r5', intfName2='r5-eth0', params2={'ip':'10.0.3.254/24'})

        # TODO: 4. Add inter-router links with specific interface names:
        #          - r1 <-> r2: r1-eth1 <-> r2-eth1
        #          - r1 <-> r3: r1-eth2 <-> r3-eth1
        #          - r1 <-> r5: r1-eth3 <-> r5-eth1
        #          - r2 <-> r4: r2-eth2 <-> r4-eth1
        #          - r3 <-> r4: r3-eth2 <-> r4-eth2
        #          - r4 <-> r5: r4-eth3 <-> r5-eth2
        self.addLink('r1', 'r2', intfName1='r1-eth1', intfName2='r2-eth1', params1={'ip': '10.0.12.1/30'}, params2= {'ip': '10.0.12.2/30'})
        self.addLink('r1', 'r3', intfName1='r1-eth2', intfName2='r3-eth1', params1={'ip': '10.0.13.1/30'}, params2= {'ip': '10.0.13.2/30'})
        self.addLink('r1', 'r5', intfName1='r1-eth3', intfName2='r5-eth1', params1={'ip': '10.0.15.1/30'}, params2= {'ip': '10.0.15.2/30'})
        self.addLink('r2', 'r4', intfName1='r2-eth2', intfName2='r4-eth1', params1={'ip': '10.0.24.1/30'}, params2= {'ip': '10.0.24.2/30'})
        self.addLink('r3', 'r4', intfName1='r3-eth2', intfName2='r4-eth2', params1={'ip': '10.0.34.1/30'}, params2= {'ip': '10.0.34.2/30'})
        self.addLink('r4', 'r5', intfName1='r4-eth3', intfName2='r5-eth2', params1={'ip': '10.0.45.1/30'}, params2= {'ip': '10.0.45.2/30'})


def compute_routing_table(src_router):
    """
    Compute the routing table for src_router to all 3 host subnets using Dijkstra's algorithm.
    
    Tie-breaking rule: if two paths from src_router to a destination have identical
    total cost, prefer the path whose first-hop router name is lexicographically smaller
    (e.g., 'r2' < 'r3').

    Returns:
        List of tuples: (dst_subnet, next_hop_ip, egress_iface, total_cost)
        sorted by dst_subnet in ascending order ('10.0.1.0/24', '10.0.2.0/24', '10.0.3.0/24').
        For directly attached subnets: cost=0, next_hop_ip='DIRECT', egress_iface=gateway_iface.
    """
    # TODO: Implement Dijkstra's algorithm from src_router to all other routers.
    # TODO: Track both the shortest distance and the first-hop neighbor along the shortest path.
    # TODO: Break equal-cost ties by selecting the smaller first-hop router name.
    # TODO: For each host subnet in sorted(HOST_SUBNETS.keys()):
    #       - If src_router is the gateway for this subnet:
    #             entry = (subnet, 'DIRECT', gateway_iface, 0)
    #       - Else:
    #             entry = (subnet, next_hop_ip, egress_iface, total_cost)
    #       Append to routing table list.
    # use dij to find the shortest path from src to each host subnet 
    
    # run dijkstra once over routers, end with two dicts
    # dist[router] - the shortest cost to each router
    # first_hop[router] - first hop on the path from src to goal router
    pq = [(0, '', src_router)]
    dist = {}
    first_hop = {}
    visited = set()

    while pq:
        cost, fh, node = heapq.heappop(pq)
        if node in visited:
            continue

        visited.add(node)
        dist[node] = cost
        first_hop[node] = fh

        for neighbor, edge_cost in ADJ[node]:
            if neighbor in visited:
                continue
            if node == src_router: 
                new_fh = neighbor
            else:
                new_fh = fh 
            heapq.heappush(pq, (cost + edge_cost, new_fh, neighbor)) # cost, first_hop, node

    # subnet loop - for each subnet find gateway router
    routing_list = []

    # HOST_SUBNETS[subnet] = gw_router, gw_iface, gw_ip, host_name, host_ip
    
    for subnet in sorted(HOST_SUBNETS.keys()):
        gw, gw_iface = HOST_SUBNETS[subnet][0], HOST_SUBNETS[subnet][1]
        if gw == src_router:
            entry = (subnet, 'DIRECT', gw_iface, 0)
        else:
            cost = dist[gw]
            fh = first_hop[gw]
            iface, nh = LINK_DETAILS[src_router,fh] 
            entry = (subnet, nh, iface, dist[gw])
        routing_list.append(entry)

    return routing_list


def install_routes(net, all_tables):
    """
    Configure interface IP addresses, enable Linux kernel forwarding on routers,
    disable rp_filter, set host default gateways, and install the computed non-direct
    routes into each router's Linux kernel table using 'ip route replace'.
    """
    # TODO: 1. Assign IP addresses to all interfaces using INTERFACE_IPS:
    #          For each node and interface, run:
    #              ip addr flush dev <iface>
    #              ip addr add <ip_cidr> dev <iface>
    #              ip link set <iface> up

    for node_name, interfaces in INTERFACE_IPS.items():
        node = net.get(node_name)
        for iface, ip_cidr in interfaces.items():
            node.cmd(f'ip addr flush dev {iface}')
            node.cmd(f'ip addr add {ip_cidr} dev {iface}')
            node.cmd(f'ip link set {iface} up')

    # TODO: 2. For each router r1..r5:
    #          - Enable kernel forwarding: sysctl -w net.ipv4.ip_forward=1
    #          - Disable reverse path filtering on all interfaces:
    #              for f in /proc/sys/net/ipv4/conf/*/rp_filter; do echo 0 > $f; done
    #          - For each route (dst, nh, iface, cost) in all_tables[r_name]:
    #              if nh != 'DIRECT':
    #                  ip route replace <dst> via <nh> dev <iface>
    for n_router in ROUTERS:
        node = net.get(n_router)
        node.cmd('sysctl -w net.ipv4.ip_forward=1')
        node.cmd(f'for f in /proc/sys/net/ipv4/conf/*/rp_filter; do echo 0 > $f; done')

        for dst, nh, iface, cost in all_tables[n_router]:
            if nh != 'DIRECT':
                node.cmd(f'ip route replace {dst} via {nh} dev {iface}')

            
    # TODO: 3. For each host h1..h3:
    #          Set default route via its gateway IP:
    #              ip route replace default via <gateway_ip> dev <host_iface>
    for router, gw_iface, gw_ip, host, host_ip in HOST_SUBNETS.values():
        node = net.get(host)
        node.cmd(f'ip route replace default via {gw_ip} dev {list(INTERFACE_IPS[host])[0]}')


def print_tables():
    """Print the routing table for every router in the exact mandatory format."""
    for r in sorted(ROUTERS):
        table = compute_routing_table(r)
        for dst, nh, iface, cost in table:
            print(f"[ROUTE] router={r} dst={dst} nh={nh} iface={iface} cost={cost}", flush=True)


if __name__ == '__main__':
    if '--print-tables' in sys.argv:
        print_tables()
        sys.exit(0)

    # Standalone execution: launch Mininet with WeightedMeshTopo and install routes
    setLogLevel('info')
    os.system('sudo pkill -f ovs-testcontr || true')
    os.system('sudo fuser -k 6653/tcp || true')

    all_tables = {r: compute_routing_table(r) for r in ROUTERS}
    topo = WeightedMeshTopo()
    net = Mininet(topo=topo, controller=None, link=TCLink, autoSetMacs=True, build=True)
    net.start()

    install_routes(net, all_tables)

    print("\nRouting tables calculated by Dijkstra:")
    print_tables()

    h1, h2, h3 = net.get('h1', 'h2', 'h3')
    print("\nTesting pings (will fail until TODOs are completed):")
    print(f"h1 -> h2: {h1.cmd('ping -c2 -W2 10.0.2.1')}")
    print(f"h1 -> h3: {h1.cmd('ping -c2 -W2 10.0.3.1')}")
    print(f"h2 -> h3: {h2.cmd('ping -c2 -W2 10.0.3.1')}")

    if '--test' not in sys.argv:
        input("\n[task2_dijkstra] Press Enter to stop network and cleanup...")

    net.stop()

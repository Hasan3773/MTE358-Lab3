#!/usr/bin/env python3
# ──────────────────────────────────────────────────────────────────────────────
# router_fw.py — User-space forwarder for r1 (Starter Code)
#
# What this script does:
#   • Listens for IP packets on r1 (Mininet host acting as a router).
#   • Chooses an egress interface using Longest Prefix Match (LPM).
#   • Breaks ties between equal-length prefixes deterministically
#     (lexicographically smaller next-hop IP wins).
#   • Applies per-destination TTL policies:
#       - to 10.0.2.0/24 (h2): set TTL = 40
#       - to 10.0.4.0/24 (h4): decrement TTL by 1 (drop if incoming TTL <= 1)
#       - other destinations: leave TTL unchanged
#   • Logs all forwarding and drop decisions to stdout.
#   • Rewrites checksums/lengths and sends the packet out the chosen interface.
#
# Complete the TODOs:
#   • Define all 7 required routes in ROUTES.
#   • Implement LPM with deterministic tie-breaking in lpm_select(...).
#   • Implement prefix-based TTL policy lookup in get_ttl_policy(...).
#   • Implement TTL enforcement, drop logic, logging, and sending in handle(...).
# ──────────────────────────────────────────────────────────────────────────────

from scapy.all import sniff, send, IP          # Scapy: sniff packets, send packets, access IP layer
from ipaddress import ip_network, ip_address   # Standard IP math: CIDR parsing & membership checks
import os                                      # For sysctl to disable kernel IP forwarding

# Interfaces we sniff on (ingress).
#   - r1-eth0 faces h1 (source host)
#   - r1-eth1 faces r2 (next hop towards destination hosts)
IN_IFACES = ['r1-eth0', 'r1-eth1']

# User-space routing table for r1.
# Each entry is a tuple: (destination_prefix_CIDR, next_hop_ip, egress_interface).
# Section 5.2 requires exactly 7 routes:
#   1. Specific /24 to 10.0.2.0/24 via r2 (10.0.12.2, r1-eth1)
#   2. Duplicate /24 to 10.0.2.0/24 via decoy r3 (10.0.13.2, r1-eth2) [tie-break test]
#   3. Specific /24 to 10.0.3.0/24 via r2 (10.0.12.2, r1-eth1)
#   4. Specific /24 to 10.0.4.0/24 via r2 (10.0.12.2, r1-eth1)
#   5. Local /24 back towards h1 (10.0.1.1, r1-eth0)
#   6. Aggregate /8 to 10.0.0.0/8 via decoy r3 (10.0.13.2, r1-eth2) [LPM specificity test]
#   7. Default /0 to 0.0.0.0/0 via decoy r3 (10.0.13.2, r1-eth2)
ROUTES = [
    ("10.0.2.0/24", "10.0.12.2", "r1-eth1"),   # TODO: 1. Specific /24 to 10.0.2.0/24 via r2
    ("10.0.2.0/24", "10.0.13.2", "r1-eth2"),   # TODO: 2. Duplicate /24 to 10.0.2.0/24 via decoy r3
    ("10.0.3.0/24", "10.0.12.2", "r1-eth1"),   # TODO: 3. Specific /24 to 10.0.3.0/24 via r2
    ("10.0.4.0/24", "10.0.12.2", "r1-eth1"),   # TODO: 4. Specific /24 to 10.0.4.0/24 via r2
    ("10.0.1.0/24", "10.0.1.1", "r1-eth0"),   # TODO: 5. Local /24 back towards h1
    ("10.0.0.0/8", "10.0.13.2", "r1-eth2"),   # TODO: 6. Aggregate /8 to 10.0.0.0/8 via decoy r3
    ("0.0.0.0/0", "10.0.13.2", "r1-eth2"),   # TODO: 7. Default /0 to 0.0.0.0/0 via decoy r3
]

# Disable kernel forwarding to ensure only THIS script forwards on r1.
os.system('sysctl -w net.ipv4.ip_forward=0 >/dev/null 2>&1')

def lpm_select(dst_ip_str):
    """
    Return (next_hop_ip, egress_iface) by Longest Prefix Match (LPM).
    Deterministic tie-break: if two routes have the same prefix length,
    prefer the lexicographically smaller next-hop IP (standard string comparison).
    If no matching route is found, return (None, None).
    """
    # TODO: Parse dst_ip_str using ipaddress.ip_address.
    ip = ip_address(dst_ip_str)
    next_hop_ip = None
    egress_iface = None
    highest_prefix = None

    # TODO: Iterate over ROUTES and find the entry with the longest prefix
    #       length containing the destination address.
    for dst,hop,interface in ROUTES:
        net = ip_network(dst)
        if ip not in net:
            continue
        prefix = net.prefixlen

        if highest_prefix is None or prefix > highest_prefix:
            next_hop_ip = hop
            egress_iface = interface
            highest_prefix = prefix     
        elif prefix == highest_prefix and hop < next_hop_ip:
            next_hop_ip = hop
            egress_iface = interface

    # TODO: If multiple matching entries share the same longest prefix length,
    #       break ties by picking the one with the lexicographically smaller
    #       next_hop_ip string (e.g. "10.0.12.2" < "10.0.13.2").
    # TODO: Return (next_hop_ip, egress_iface) or (None, None).
    return (next_hop_ip, egress_iface)

def clear_len_cksum(layer):
    """
    Ask Scapy to recompute length/checksum for a header/payload layer.
    Deleting these attributes forces recomputation when sending.
    """
    for f in ('len', 'chksum'):
        if hasattr(layer, f):
            try:
                delattr(layer, f)
            except Exception:
                pass

# Per-destination TTL policy table.
#   • 'set40'     → overwrite TTL with 40
#   • 'decrement' → subtract 1 from incoming TTL (drop if incoming TTL <= 1)
TTL_POLICIES = [
    ('10.0.2.0/24', 'set40'),      # Traffic to h2 subnet: force TTL = 40
    ('10.0.4.0/24', 'decrement'),  # Traffic to h4 subnet: TTL := TTL - 1
]

def get_ttl_policy(dst_ip_str):
    """
    Return the TTL mode ('set40' / 'decrement' / None) based on destination.
    Checks the TTL_POLICIES table using prefix membership.
    """
    # TODO: Parse dst_ip_str and check if it belongs to any prefix in TTL_POLICIES.
    #       Return the corresponding mode ('set40' or 'decrement'), or None.
    ip = ip_address(dst_ip_str)
    for network, ttl_mode in TTL_POLICIES: 
        net = ip_network(network)
        if ip in net:
            return ttl_mode
    return None

def handle(pkt):
    """
    Per-packet handler invoked by scapy.sniff(prn=handle).
    Implements route selection, TTL policy, logging, and transmit.
    """
    # Only handle IPv4 packets (ignore ARP, IPv6, etc.)
    if IP not in pkt:
        return

    dst_ip = pkt[IP].dst

    # 1. Route lookup
    nh, egress = lpm_select(dst_ip)
    if not nh or not egress:
        # TODO: Print mandatory drop log line:
        print(f"[DROP] dst={dst_ip} reason=NO_ROUTE", flush=True)

        # [DROP] dst=<dst_ip> reason=NO_ROUTE
        # Make sure to include flush=True
        return

    # 2. Avoid re-forwarding a packet we just transmitted (loop prevention)
    if getattr(pkt, 'sniffed_on', None) == egress:
        return

    # 3. Work on copies so the original captured packet remains untouched
    ip2 = pkt[IP].copy()             # header copy (we will modify ttl here)
    l4  = pkt[IP].payload.copy()     # L4 payload (ICMP, UDP, TCP)

    # 4. TTL policy application
    mode = get_ttl_policy(dst_ip)
    if mode == 'set40':
        # TODO: Set ip2.ttl = 40
        ip2.ttl = 40

    elif mode == 'decrement':
        # TODO: Check if incoming TTL <= 1:
        #       If so, print mandatory drop log line:
        #           [DROP] dst=<dst_ip> reason=TTL_EXPIRED
        #       and return immediately WITHOUT sending the packet.
        #       Otherwise: decrement TTL by 1 (ip2.ttl = ip2.ttl - 1).
        
        if (ip2.ttl <= 1):
            print(f"[DROP] dst={dst_ip} reason=TTL_EXPIRED", flush=True)
            return
        else: 
            ip2.ttl = ip2.ttl - 1

    # If no policy matched (mode is None), leave ip2.ttl unchanged.

    # 5. Clear checksums/lengths so Scapy recalculates them
    clear_len_cksum(ip2)
    clear_len_cksum(l4)

    # 6. Mandatory forward log
    # TODO: Print forward log line in the exact format:
    # [FWD] dst=<dst_ip> nh=<next_hop_ip> iface=<egress_iface> ttl=<new_ttl>
    print(f"[FWD] dst={dst_ip} nh={nh} iface={egress} ttl={ip2.ttl}", flush=True)
    # Make sure to include flush=True

    # 7. Transmit packet out egress interface
    # TODO: Send the modified packet using Scapy's send(ip2 / l4, iface=egress, verbose=False)
    send(ip2 / l4, iface=egress, verbose=False)
    
if __name__ == '__main__':
    print('[router_fw] listening on', IN_IFACES, flush=True)
    sniff(iface=IN_IFACES, filter="ip", prn=handle, store=False)

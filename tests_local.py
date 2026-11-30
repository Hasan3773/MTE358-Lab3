#!/usr/bin/env python3
# ──────────────────────────────────────────────────────────────────────────────
# tests_local.py — Local Mininet-based test suite for Router Lab (Tasks 1 & 2)
#
# What this script tests:
#   Task 1 (User-Space Forwarding on r1):
#     • T1_REACHABILITY: h1 can ping h2, h3, and h4.
#     • T1_LPM_AND_TIEBREAK: packets forward out r1-eth1, 0 leak to decoy r1-eth2.
#     • T1_TTL_POLICIES: TTL=40 (h2), TTL=64 (h3), TTL=63 (h4), drop on TTL<=1 (h4).
#     • T1_STDOUT_FORMAT: router_fw.py logs match [FWD] and [DROP] format.
#
#   Task 2 (Control Plane Routing & Dijkstra):
#     • T2_DIJKSTRA_TABLES: task2_dijkstra.py --print-tables outputs all 15 routes.
#     • T2_MESH_CONNECTIVITY: full-mesh pings succeed and traceroutes follow shortest paths.
# ──────────────────────────────────────────────────────────────────────────────

import sys, os, time, re, subprocess
from pathlib import Path
from mininet.net import Mininet
from mininet.link import TCLink
from mininet.log import setLogLevel

setLogLevel('warning')

SCRIPT_DIR = Path(__file__).resolve().parent
FW_PATH = SCRIPT_DIR / "router_fw.py"
TASK2_PATH = SCRIPT_DIR / "task2_dijkstra.py"
TOPO_T1_PATH = SCRIPT_DIR / "topo_routerlab.py"

EXPECTED_T2_ROUTES = [
    "[ROUTE] router=r1 dst=10.0.1.0/24 nh=DIRECT iface=r1-eth0 cost=0",
    "[ROUTE] router=r1 dst=10.0.2.0/24 nh=10.0.13.2 iface=r1-eth2 cost=2",
    "[ROUTE] router=r1 dst=10.0.3.0/24 nh=10.0.13.2 iface=r1-eth2 cost=3",
    "[ROUTE] router=r2 dst=10.0.1.0/24 nh=10.0.12.1 iface=r2-eth1 cost=2",
    "[ROUTE] router=r2 dst=10.0.2.0/24 nh=10.0.24.2 iface=r2-eth2 cost=2",
    "[ROUTE] router=r2 dst=10.0.3.0/24 nh=10.0.24.2 iface=r2-eth2 cost=3",
    "[ROUTE] router=r3 dst=10.0.1.0/24 nh=10.0.13.1 iface=r3-eth1 cost=1",
    "[ROUTE] router=r3 dst=10.0.2.0/24 nh=10.0.34.2 iface=r3-eth2 cost=1",
    "[ROUTE] router=r3 dst=10.0.3.0/24 nh=10.0.34.2 iface=r3-eth2 cost=2",
    "[ROUTE] router=r4 dst=10.0.1.0/24 nh=10.0.34.1 iface=r4-eth2 cost=2",
    "[ROUTE] router=r4 dst=10.0.2.0/24 nh=DIRECT iface=r4-eth0 cost=0",
    "[ROUTE] router=r4 dst=10.0.3.0/24 nh=10.0.45.2 iface=r4-eth3 cost=1",
    "[ROUTE] router=r5 dst=10.0.1.0/24 nh=10.0.45.1 iface=r5-eth2 cost=3",
    "[ROUTE] router=r5 dst=10.0.2.0/24 nh=10.0.45.1 iface=r5-eth2 cost=1",
    "[ROUTE] router=r5 dst=10.0.3.0/24 nh=DIRECT iface=r5-eth0 cost=0",
]


def cleanup_env():
    """Clean up lingering OpenFlow controllers, Mininet processes, and temporary files."""
    os.system('sudo pkill -f ovs-testcontr || true')
    os.system('sudo fuser -k 6653/tcp || true')
    os.system('sudo mn -c >/dev/null 2>&1 || true')
    os.system('rm -f /tmp/router_fw.log /tmp/router_fw.pid /tmp/egress_*.txt')


def run_task1_tests():
    """Execute all automated tests for Task 1."""
    reach_ok = False
    lpm_ok = False
    ttl_ok = False
    stdout_ok = False

    net = None
    try:
        cleanup_env()

        # Import Task 1 topology
        sys.path.insert(0, str(SCRIPT_DIR))
        from topo_routerlab import TwoUplinkLPMTopo

        topo = TwoUplinkLPMTopo()
        net = Mininet(topo=topo, controller=None, link=TCLink, autoSetMacs=True, build=True)
        net.start()

        h1, h2, h3, h4 = net.get('h1', 'h2', 'h3', 'h4')
        r1, r2, r3 = net.get('r1', 'r2', 'r3')

        # Interface IP configuration
        r1.cmd('ip addr flush dev r1-eth0'); r1.cmd('ip addr add 10.0.1.254/24 dev r1-eth0; ip link set r1-eth0 up')
        r1.cmd('ip addr flush dev r1-eth1'); r1.cmd('ip addr add 10.0.12.1/30 dev r1-eth1; ip link set r1-eth1 up')
        r1.cmd('ip addr flush dev r1-eth2'); r1.cmd('ip addr add 10.0.13.1/30 dev r1-eth2; ip link set r1-eth2 up')
        r2.cmd('ip addr flush dev r2-eth0'); r2.cmd('ip addr add 10.0.12.2/30 dev r2-eth0; ip link set r2-eth0 up')
        r2.cmd('ip addr flush dev r2-eth1'); r2.cmd('ip addr add 10.0.2.254/24 dev r2-eth1; ip link set r2-eth1 up')
        r2.cmd('ip addr flush dev r2-eth2'); r2.cmd('ip addr add 10.0.3.254/24 dev r2-eth2; ip link set r2-eth2 up')
        r2.cmd('ip addr flush dev r2-eth3'); r2.cmd('ip addr add 10.0.4.254/24 dev r2-eth3; ip link set r2-eth3 up')
        r3.cmd('ip addr flush dev r3-eth0'); r3.cmd('ip addr add 10.0.13.2/30 dev r3-eth0; ip link set r3-eth0 up')

        # Disable NIC offload on r1
        for iface in ('r1-eth0', 'r1-eth1', 'r1-eth2'):
            r1.cmd(f'ethtool -K {iface} rx off tx off tso off gso off gro off 2>/dev/null || true')

        # Default routes on hosts
        h1.cmd('ip route replace default via 10.0.1.254')
        h2.cmd('ip route replace default via 10.0.2.254')
        h3.cmd('ip route replace default via 10.0.3.254')
        h4.cmd('ip route replace default via 10.0.4.254')

        # Sysctl forwarding knobs
        r1.cmd('sysctl -w net.ipv4.ip_forward=0')
        r2.cmd('sysctl -w net.ipv4.ip_forward=1')
        r3.cmd('sysctl -w net.ipv4.ip_forward=0')

        # Static routes for r1 next-hop send and r2 return path
        r1.cmd('ip route replace 10.0.2.0/24 via 10.0.12.2 dev r1-eth1')
        r1.cmd('ip route replace 10.0.3.0/24 via 10.0.12.2 dev r1-eth1')
        r1.cmd('ip route replace 10.0.4.0/24 via 10.0.12.2 dev r1-eth1')
        r2.cmd('ip route replace 10.0.1.0/24 via 10.0.12.1 dev r2-eth0')

        # Warm-up r1-r2 ARP before starting user-space forwarder
        r1.cmd('ping -c1 -W1 10.0.12.2 >/dev/null 2>&1 || true')
        r2.cmd('ping -c1 -W1 10.0.12.1 >/dev/null 2>&1 || true')

        # Start user-space forwarder on r1
        r1.cmd(f'python3 {FW_PATH} > /tmp/router_fw.log 2>&1 & echo $! > /tmp/router_fw.pid')
        time.sleep(2)

        # Warm-up pings to populate host ARP tables
        h1.cmd('ping -c1 -W1 10.0.2.1  >/dev/null 2>&1 || true')
        h2.cmd('ping -c1 -W1 10.0.1.1  >/dev/null 2>&1 || true')
        h1.cmd('ping -c1 -W1 10.0.3.1  >/dev/null 2>&1 || true')
        h3.cmd('ping -c1 -W1 10.0.1.1  >/dev/null 2>&1 || true')
        h1.cmd('ping -c1 -W1 10.0.4.1  >/dev/null 2>&1 || true')
        h4.cmd('ping -c1 -W1 10.0.1.1  >/dev/null 2>&1 || true')
        time.sleep(1)

        # Start packet captures on r1 interfaces
        r1.cmd('timeout 8 tcpdump -l -n -vv -i r1-eth1 icmp and dst 10.0.2.1 -c1 > /tmp/egress_eth1_h2.txt 2>/dev/null &')
        r1.cmd('timeout 8 tcpdump -l -n -vv -i r1-eth1 icmp and dst 10.0.3.1 -c1 > /tmp/egress_eth1_h3.txt 2>/dev/null &')
        r1.cmd('timeout 8 tcpdump -l -n -vv -i r1-eth1 icmp and dst 10.0.4.1 -c1 > /tmp/egress_eth1_h4.txt 2>/dev/null &')
        r1.cmd("timeout 8 tcpdump -l -n -i r1-eth2 'icmp and (dst 10.0.2.1 or dst 10.0.3.1 or dst 10.0.4.1)' -c1 > /tmp/egress_eth2.txt 2>/dev/null &")

        # Graded reachability pings
        out_h2 = h1.cmd('ping -c3 -W2 10.0.2.1')
        out_h3 = h1.cmd('ping -c3 -W2 10.0.3.1')
        out_h4 = h1.cmd('ping -c3 -W2 10.0.4.1')

        reach_h2 = any(f'{i} received' in out_h2 for i in (1, 2, 3))
        reach_h3 = any(f'{i} received' in out_h3 for i in (1, 2, 3))
        reach_h4 = any(f'{i} received' in out_h4 for i in (1, 2, 3))
        reach_ok = reach_h2 and reach_h3 and reach_h4

        time.sleep(2)

        # Inspect captured TTLs
        cap_h2 = r1.cmd('cat /tmp/egress_eth1_h2.txt')
        m_h2 = re.search(r'ttl (\d+)', cap_h2)
        ttl40_ok = bool(m_h2 and m_h2.group(1) == '40')

        cap_h3 = r1.cmd('cat /tmp/egress_eth1_h3.txt')
        m_h3 = re.search(r'ttl (\d+)', cap_h3)
        ttl64_ok = bool(m_h3 and m_h3.group(1) == '64')

        cap_h4 = r1.cmd('cat /tmp/egress_eth1_h4.txt')
        m_h4 = re.search(r'ttl (\d+)', cap_h4)
        ttl63_ok = bool(m_h4 and m_h4.group(1) == '63')

        # Test TTL <= 1 drop to h4
        out_drop = h1.cmd('ping -c1 -t 1 -W1 10.0.4.1')
        drop_ok = ('0 received' in out_drop) or ('100% packet loss' in out_drop)

        ttl_ok = ttl40_ok and ttl64_ok and ttl63_ok and drop_ok

        # Inspect LPM and decoy interface
        eth2_out = r1.cmd('cat /tmp/egress_eth2.txt 2>/dev/null || true').strip()
        eth2_lines = len(eth2_out.splitlines()) if eth2_out else 0
        lpm_ok = (cap_h2.strip() != '') and (cap_h3.strip() != '') and (cap_h4.strip() != '') and (eth2_lines == 0)

        # Terminate forwarder to read complete log
        r1.cmd('kill -9 $(cat /tmp/router_fw.pid) >/dev/null 2>&1 || true')
        time.sleep(1)

        log = r1.cmd('cat /tmp/router_fw.log 2>/dev/null || true')
        fwd_h2 = '[FWD] dst=10.0.2.1 nh=10.0.12.2 iface=r1-eth1 ttl=40' in log
        fwd_h3 = '[FWD] dst=10.0.3.1 nh=10.0.12.2 iface=r1-eth1 ttl=64' in log
        fwd_h4 = '[FWD] dst=10.0.4.1 nh=10.0.12.2 iface=r1-eth1 ttl=63' in log
        drop_h4 = '[DROP] dst=10.0.4.1 reason=TTL_EXPIRED' in log
        stdout_ok = fwd_h2 and fwd_h3 and fwd_h4 and drop_h4

        if not (reach_ok and lpm_ok and ttl_ok and stdout_ok):
            print('\n--- TASK 1 DEBUG DUMPS ---')
            print(f'reach_h2={reach_h2}, reach_h3={reach_h3}, reach_h4={reach_h4}')
            print(f'ttl40={ttl40_ok}, ttl64={ttl64_ok}, ttl63={ttl63_ok}, drop={drop_ok}')
            print(f'eth2_lines={eth2_lines}')
            print(f'fwd_h2={fwd_h2}, fwd_h3={fwd_h3}, fwd_h4={fwd_h4}, drop_h4={drop_h4}')
            print('[router_fw.log]:\n', log)

    except Exception as e:
        print(f"[ERROR in Task 1 tests]: {e}")
    finally:
        if net:
            net.stop()
        cleanup_env()

    return reach_ok, lpm_ok, ttl_ok, stdout_ok


def run_task2_tests():
    """Execute all automated tests for Task 2."""
    tables_ok = False
    mesh_ok = False

    # ── Test 2A: Routing table output (--print-tables) ────────────────────────
    try:
        cmd = [sys.executable, str(TASK2_PATH), '--print-tables']
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        stdout_lines = [line.strip() for line in res.stdout.strip().splitlines() if line.strip().startswith('[ROUTE]')]
        if stdout_lines == EXPECTED_T2_ROUTES:
            tables_ok = True
        else:
            print("\n--- TASK 2 TABLE MISMATCH ---")
            print("Expected 15 lines:")
            for l in EXPECTED_T2_ROUTES:
                print("  ", l)
            print("Got lines:")
            for l in stdout_lines:
                print("  ", l)
    except Exception as e:
        print(f"[ERROR testing Task 2 tables]: {e}")

    # ── Test 2B: Mininet mesh connectivity & traceroutes ──────────────────────
    net = None
    try:
        cleanup_env()
        sys.path.insert(0, str(SCRIPT_DIR))
        from task2_dijkstra import WeightedMeshTopo, compute_routing_table, install_routes, ROUTERS

        all_tables = {r: compute_routing_table(r) for r in ROUTERS}
        topo = WeightedMeshTopo()
        net = Mininet(topo=topo, controller=None, link=TCLink, autoSetMacs=True, build=True)
        net.start()

        install_routes(net, all_tables)

        h1, h2, h3 = net.get('h1', 'h2', 'h3')

        # Full mesh pings
        p12 = '0% packet loss' in h1.cmd('ping -c2 -W2 10.0.2.1')
        p13 = '0% packet loss' in h1.cmd('ping -c2 -W2 10.0.3.1')
        p21 = '0% packet loss' in h2.cmd('ping -c2 -W2 10.0.1.1')
        p23 = '0% packet loss' in h2.cmd('ping -c2 -W2 10.0.3.1')
        p31 = '0% packet loss' in h3.cmd('ping -c2 -W2 10.0.1.1')
        p32 = '0% packet loss' in h3.cmd('ping -c2 -W2 10.0.2.1')

        ping_mesh_ok = p12 and p13 and p21 and p23 and p31 and p32

        # Shortest path traceroutes
        tr_12 = h1.cmd('traceroute -n -w 1 10.0.2.1')
        tr_13 = h1.cmd('traceroute -n -w 1 10.0.3.1')
        tr_23 = h2.cmd('traceroute -n -w 1 10.0.3.1')

        # Verify expected hops:
        # h1 -> h2 passes r1 (10.0.1.254), r3 (10.0.13.2), r4 (10.0.34.2), h2 (10.0.2.1)
        tr12_ok = ('10.0.1.254' in tr_12) and ('10.0.13.2' in tr_12) and ('10.0.34.2' in tr_12) and ('10.0.2.1' in tr_12)

        # h1 -> h3 passes r1 (10.0.1.254), r3 (10.0.13.2), r4 (10.0.34.2), r5 (10.0.45.2), h3 (10.0.3.1)
        tr13_ok = ('10.0.1.254' in tr_13) and ('10.0.13.2' in tr_13) and ('10.0.34.2' in tr_13) and ('10.0.45.2' in tr_13) and ('10.0.3.1' in tr_13)

        # h2 -> h3 passes r4 (10.0.2.254), r5 (10.0.45.2), h3 (10.0.3.1)
        tr23_ok = ('10.0.2.254' in tr_23) and ('10.0.45.2' in tr_23) and ('10.0.3.1' in tr_23)

        trace_ok = tr12_ok and tr13_ok and tr23_ok
        mesh_ok = ping_mesh_ok and trace_ok

        if not mesh_ok:
            print("\n--- TASK 2 MESH DEBUG DUMPS ---")
            print(f"p12={p12}, p13={p13}, p21={p21}, p23={p23}, p31={p31}, p32={p32}")
            print(f"tr12_ok={tr12_ok}, tr13_ok={tr13_ok}, tr23_ok={tr23_ok}")
            print("traceroute h1->h2:\n", tr_12)
            print("traceroute h1->h3:\n", tr_13)
            print("traceroute h2->h3:\n", tr_23)

    except Exception as e:
        print(f"[ERROR testing Task 2 mesh]: {e}")
    finally:
        if net:
            net.stop()
        cleanup_env()

    return tables_ok, mesh_ok


def run():
    """Main entrypoint for local test runner and autograder."""
    t1_only = '--t1-only' in sys.argv
    t2_only = '--t2-only' in sys.argv

    reach_ok = False
    lpm_ok = False
    ttl_ok = False
    stdout_ok = False
    tables_ok = False
    mesh_ok = False

    if not t2_only:
        reach_ok, lpm_ok, ttl_ok, stdout_ok = run_task1_tests()

    if not t1_only:
        tables_ok, mesh_ok = run_task2_tests()

    print('T1_REACHABILITY      :', 'PASS' if reach_ok else 'FAIL')
    print('T1_LPM_AND_TIEBREAK  :', 'PASS' if lpm_ok else 'FAIL')
    print('T1_TTL_POLICIES      :', 'PASS' if ttl_ok else 'FAIL')
    print('T1_STDOUT_FORMAT     :', 'PASS' if stdout_ok else 'FAIL')
    print('T2_DIJKSTRA_TABLES   :', 'PASS' if tables_ok else 'FAIL')
    print('T2_MESH_CONNECTIVITY :', 'PASS' if mesh_ok else 'FAIL')


if __name__ == '__main__':
    run()

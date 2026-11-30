#!/usr/bin/env python3
import os, shutil
from pathlib import Path
from mininet.net import Mininet
from mininet.link import TCLink
from mininet.log import setLogLevel
from topo_routerlab import TwoUplinkLPMTopo

setLogLevel('info')

SCRIPT_DIR = Path(__file__).resolve().parent
FW_PATH = SCRIPT_DIR / "router_fw.py"

def sh(n, cmd):
    print(f"[{n.name}]$ {cmd}")
    out = n.cmd(cmd)
    print(out)
    return out

if __name__ == '__main__':
    # Make sure no controller process interferes
    os.system('sudo pkill -f ovs-testcontr || true')
    os.system('sudo fuser -k 6653/tcp || true')

    topo = TwoUplinkLPMTopo()
    net = Mininet(topo=topo, controller=None, link=TCLink, autoSetMacs=True, build=True)
    net.start()

    h1, h2, h3, h4 = net.get('h1', 'h2', 'h3', 'h4')
    r1, r2, r3 = net.get('r1', 'r2', 'r3')

    # IP addressing on router ports
    r1.cmd('ip addr flush dev r1-eth0'); r1.cmd('ip addr add 10.0.1.254/24 dev r1-eth0; ip link set r1-eth0 up')
    r1.cmd('ip addr flush dev r1-eth1'); r1.cmd('ip addr add 10.0.12.1/30 dev r1-eth1; ip link set r1-eth1 up')
    r1.cmd('ip addr flush dev r1-eth2'); r1.cmd('ip addr add 10.0.13.1/30 dev r1-eth2; ip link set r1-eth2 up')
    r2.cmd('ip addr flush dev r2-eth0'); r2.cmd('ip addr add 10.0.12.2/30 dev r2-eth0; ip link set r2-eth0 up')
    r2.cmd('ip addr flush dev r2-eth1'); r2.cmd('ip addr add 10.0.2.254/24 dev r2-eth1; ip link set r2-eth1 up')
    r2.cmd('ip addr flush dev r2-eth2'); r2.cmd('ip addr add 10.0.3.254/24 dev r2-eth2; ip link set r2-eth2 up')
    r2.cmd('ip addr flush dev r2-eth3'); r2.cmd('ip addr add 10.0.4.254/24 dev r2-eth3; ip link set r2-eth3 up')
    r3.cmd('ip addr flush dev r3-eth0'); r3.cmd('ip addr add 10.0.13.2/30 dev r3-eth0; ip link set r3-eth0 up')

    # Disable NIC offloads on r1 (helps Scapy checksuming)
    for iface in ('r1-eth0', 'r1-eth1', 'r1-eth2'):
        r1.cmd(f'ethtool -K {iface} rx off tx off tso off gso off gro off 2>/dev/null || true')

    # Default routes on hosts
    h1.cmd('ip route replace default via 10.0.1.254')
    h2.cmd('ip route replace default via 10.0.2.254')
    h3.cmd('ip route replace default via 10.0.3.254')
    h4.cmd('ip route replace default via 10.0.4.254')

    # Forwarding knobs
    r1.cmd('sysctl -w net.ipv4.ip_forward=0')
    r2.cmd('sysctl -w net.ipv4.ip_forward=1')
    r3.cmd('sysctl -w net.ipv4.ip_forward=0')

    # Explicit static routes for r1 next-hop send and r2 return paths
    r1.cmd('ip route replace 10.0.2.0/24 via 10.0.12.2 dev r1-eth1')
    r1.cmd('ip route replace 10.0.3.0/24 via 10.0.12.2 dev r1-eth1')
    r1.cmd('ip route replace 10.0.4.0/24 via 10.0.12.2 dev r1-eth1')
    r2.cmd('ip route replace 10.0.1.0/24 via 10.0.12.1 dev r2-eth0')

    print('\\n[r1] ip -br addr:\\n', r1.cmd('ip -br addr'))
    print('[r2] ip -br addr:\\n', r2.cmd('ip -br addr'))
    print('[r1] routes:\\n', r1.cmd('ip route show'))
    print('[r2] routes:\\n', r2.cmd('ip route show'))

    print('\\n*** Launching user-space forwarder on r1 ...')
    r1.cmd('python3 - <<\"PY\" >/tmp/scapy_check.txt 2>&1\nfrom scapy.all import IP\nprint(\"SCAPY_OK\")\nPY')
    print('[r1] scapy check:\\n', r1.cmd('cat /tmp/scapy_check.txt || true'))
    r1.cmd(f'python3 {FW_PATH} >/tmp/router_fw.log 2>&1 & echo $! > /tmp/router_fw.pid')
    os.system('sleep 2')

    # ARP warm-up
    r1.cmd('ping -c1 -W1 10.0.12.2 >/dev/null 2>&1 || true')
    r2.cmd('ping -c1 -W1 10.0.12.1 >/dev/null 2>&1 || true')
    h1.cmd('ping -c1 -W1 10.0.2.1  >/dev/null 2>&1 || true')
    h2.cmd('ping -c1 -W1 10.0.1.1  >/dev/null 2>&1 || true')
    h1.cmd('ping -c1 -W1 10.0.3.1  >/dev/null 2>&1 || true')
    h3.cmd('ping -c1 -W1 10.0.1.1  >/dev/null 2>&1 || true')
    h1.cmd('ping -c1 -W1 10.0.4.1  >/dev/null 2>&1 || true')
    h4.cmd('ping -c1 -W1 10.0.1.1  >/dev/null 2>&1 || true')

    print('\\n*** Quick test: ping h1 -> h2, h3, h4 (may fail until TODOs done)')
    sh(h1, 'ping -c2 -W2 10.0.2.1 || true')
    sh(h1, 'ping -c2 -W2 10.0.3.1 || true')
    sh(h1, 'ping -c2 -W2 10.0.4.1 || true')

    if shutil.which('traceroute'):
        sh(h1, 'traceroute -n -m 6 10.0.2.1 || true')
        sh(h1, 'traceroute -n -m 6 10.0.3.1 || true')
        sh(h1, 'traceroute -n -m 6 10.0.4.1 || true')

    input('\\n[run_lab] Press Enter to stop and cleanup...')
    r1.cmd('kill -9 $(cat /tmp/router_fw.pid) >/dev/null 2>&1 || true')
    net.stop()

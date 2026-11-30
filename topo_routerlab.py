#!/usr/bin/env python3
from mininet.topo import Topo

class TwoUplinkLPMTopo(Topo):
    def build(self):
        # Hosts
        h1 = self.addHost('h1', ip='10.0.1.1/24')
        h2 = self.addHost('h2', ip='10.0.2.1/24')
        h3 = self.addHost('h3', ip='10.0.3.1/24')
        h4 = self.addHost('h4', ip='10.0.4.1/24')

        # Routers (as plain hosts running user-space forwarder on r1)
        r1 = self.addHost('r1')
        r2 = self.addHost('r2')
        r3 = self.addHost('r3')

        # Links
        self.addLink(h1, r1, intfName2='r1-eth0')
        self.addLink(r1, r2, intfName1='r1-eth1', intfName2='r2-eth0')
        self.addLink(r1, r3, intfName1='r1-eth2', intfName2='r3-eth0')
        self.addLink(r2, h2, intfName1='r2-eth1')
        self.addLink(r2, h3, intfName1='r2-eth2')
        self.addLink(r2, h4, intfName1='r2-eth3')

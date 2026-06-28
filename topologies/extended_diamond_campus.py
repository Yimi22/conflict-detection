#!/usr/bin/env python3
"""Extended diamond campus Mininet topology for SDN conflict validation."""

from __future__ import annotations

import json
from pathlib import Path

from mininet.cli import CLI
from mininet.link import TCLink
from mininet.log import info, setLogLevel
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController


REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIGS_DIR = REPO_ROOT / "configs"
RUNTIME_PORT_MAP_PATH = CONFIGS_DIR / "runtime_port_map.json"

HOST_LINK_CONFIG = {"bw": 100, "delay": "1ms"}
BACKBONE_LINKS = [
    ("s5", "s1", {"bw": 20, "delay": "2ms"}),
    ("s6", "s1", {"bw": 20, "delay": "2ms"}),
    ("s1", "s2", {"bw": 5, "delay": "20ms"}),
    ("s2", "s4", {"bw": 5, "delay": "20ms"}),
    ("s1", "s3", {"bw": 20, "delay": "5ms"}),
    ("s3", "s4", {"bw": 20, "delay": "5ms"}),
    ("s4", "s7", {"bw": 20, "delay": "2ms"}),
    ("s3", "s8", {"bw": 10, "delay": "2ms"}),
    ("s9", "s1", {"bw": 20, "delay": "2ms"}),
    ("s10", "s3", {"bw": 20, "delay": "2ms"}),
]
HOST_ATTACHMENTS = [
    ("h_stu1", "10.0.1.1/8", "s5", None),
    ("h_stu2", "10.0.1.2/8", "s5", None),
    ("h_teacher", "10.0.2.1/8", "s6", None),
    ("h_admin", "10.0.2.2/8", "s6", None),
    ("h_web", "10.0.3.1/8", "s7", None),
    ("h_db", "10.0.3.2/8", "s7", None),
    ("h_cache", "10.0.3.3/8", "s7", None),
    ("h_file", "10.0.3.4/8", "s7", "00:00:00:00:00:0c"),
    ("h_monitor", "10.0.4.1/8", "s8", None),
    ("h_guest", "10.0.5.1/8", "s9", "00:00:00:00:00:09"),
    ("h_lab1", "10.0.6.1/8", "s10", "00:00:00:00:00:0a"),
    ("h_lab2", "10.0.6.2/8", "s10", "00:00:00:00:00:0b"),
]
SWITCH_CONFIG = {
    f"s{i}": f"{i:016x}" for i in range(1, 9)
}
SWITCH_CONFIG["s9"] = "0000000000000009"
SWITCH_CONFIG["s10"] = "000000000000000a"
SWITCH_IDS = list(SWITCH_CONFIG.keys())


def export_runtime_port_map(net: Mininet, output_path: Path) -> None:
    """Export switch-to-neighbor port numbers after Mininet starts."""
    port_map = {
        "controller": {"ip": "127.0.0.1", "port": 6633, "type": "RemoteController"},
        "switch_ports": {},
        "path_ports": {
            "low_bw_path": [],
            "high_bw_path": [],
            "mirror_path": [],
        },
    }

    path_edges = {
        ("s1", "s2"): "low_bw_path",
        ("s2", "s4"): "low_bw_path",
        ("s1", "s3"): "high_bw_path",
        ("s3", "s4"): "high_bw_path",
        ("s3", "s8"): "mirror_path",
    }

    for switch_name in SWITCH_IDS:
        switch = net.get(switch_name)
        neighbors = {}
        for intf in switch.intfList():
            if not getattr(intf, "link", None):
                continue
            peer_intf = intf.link.intf1 if intf.link.intf2 == intf else intf.link.intf2
            peer_node = peer_intf.node
            port_no = switch.ports.get(intf)
            if port_no is None:
                continue
            neighbors[peer_node.name] = {
                "port": int(port_no),
                "peer_intf": peer_intf.name,
                "peer_type": peer_node.__class__.__name__,
            }
        port_map["switch_ports"][switch_name] = neighbors

    for (src, dst), path_name in path_edges.items():
        src_info = port_map["switch_ports"].get(src, {}).get(dst)
        dst_info = port_map["switch_ports"].get(dst, {}).get(src)
        if src_info:
            port_map["path_ports"][path_name].append(
                {"from": src, "to": dst, "output_port": src_info["port"]}
            )
        if dst_info:
            port_map["path_ports"][path_name].append(
                {"from": dst, "to": src, "output_port": dst_info["port"]}
            )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(port_map, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    info(f"*** Runtime port map exported to {output_path}\n")


def build_network() -> Mininet:
    """Create the extended diamond campus topology."""
    setLogLevel("info")
    net = Mininet(controller=None, switch=OVSSwitch, link=TCLink, autoSetMacs=True)

    info("*** Adding remote controller c0 at 127.0.0.1:6633\n")
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6633)

    info("*** Adding switches\n")
    switches = {}
    for switch_id, dpid in SWITCH_CONFIG.items():
        switches[switch_id] = net.addSwitch(
            switch_id,
            dpid=dpid,
            protocols="OpenFlow13",
            stp=True,
        )

    info("*** Adding hosts\n")
    hosts = {}
    for host_id, ip, _, mac in HOST_ATTACHMENTS:
        host_kwargs = {"ip": ip}
        if mac:
            host_kwargs["mac"] = mac
        hosts[host_id] = net.addHost(host_id, **host_kwargs)

    info("*** Adding backbone links\n")
    for left, right, params in BACKBONE_LINKS:
        net.addLink(switches[left], switches[right], **params)

    info("*** Adding host access links\n")
    for host_id, _, switch_id, _ in HOST_ATTACHMENTS:
        net.addLink(hosts[host_id], switches[switch_id], **HOST_LINK_CONFIG)

    return net


def main() -> None:
    """Run topology and drop into Mininet CLI."""
    net = build_network()
    try:
        info("*** Starting network\n")
        net.start()
        export_runtime_port_map(net, RUNTIME_PORT_MAP_PATH)
        info("*** Topology is ready. Use pingall / iperf / ovs-ofctl for validation.\n")
        CLI(net)
    finally:
        info("*** Stopping network\n")
        net.stop()


if __name__ == "__main__":
    main()

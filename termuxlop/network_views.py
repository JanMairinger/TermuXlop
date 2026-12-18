# SPDX-License-Identifier: GPL-3.0-only
"""Present local network diagnostic results without inventing unavailable metrics."""
import ipaddress
import re
from .i18n import t

def network_rows(choice, target, port, code, lines, lang):
    rows=[]
    if target:
        rows.append((t(lang, 'network.target'),target))
    if port:
        rows.append(("TCP port",port))
    rows.append((t(lang, 'menus.result'),"OK" if code==0 else "ERROR"))
    rows.append((t(lang, 'network.exit_code'),code))
    if choice=="3" and code==0:
        rows.append((t(lang, 'network.connection'),t(lang, 'network.tcp_connection_successful')))
    interface=None
    for line in lines:
        if not line.strip():
            continue
        if choice=="2":
            try:
                addr=ipaddress.ip_address(line.strip())
                rows.append((f"IPv{addr.version}",str(addr)))
                continue
            except ValueError:
                pass
        if choice=="4":
            match=re.match(r"^\d+:\s+([^:]+):\s*(.*)",line)
            if match:
                interface=match[1]
                rows.append((t(lang, 'network.interface'),interface))
                rows.append((interface+" / "+t(lang, 'network.properties'),match[2]))
                continue
            match=re.match(r"^\s+(inet6?|link/\S+)\s+(.*)",line)
            if match:
                rows.append(((interface+" / " if interface else "")+match[1],match[2]))
                continue
        if choice=="1":
            m=re.search(r"(\d+) packets transmitted,\s*(\d+)(?: packets)? received,.*?([\d.]+)% packet loss",line)
            if m:
                rows.extend([(t(lang, 'network.sent'),m[1]),(t(lang, 'network.received'),m[2]),(t(lang, 'network.packet_loss'),m[3]+"%")])
                continue
            m=re.search(r"(?:rtt|round-trip).*?=\s*([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)\s*ms",line)
            if m:
                rows.extend(zip(("RTT min","RTT avg","RTT max","RTT mdev"),[v+" ms" for v in m.groups()]))
                continue
            m=re.search(r"(?:icmp_seq|seq)=(\d+).*?time[=<]([\d.]+)\s*ms",line)
            if m:
                rows.append((t(lang, 'network.packet')+" "+m[1],line.strip()))
                continue
        rows.append((t(lang, 'menus.diagnostic'),line.strip()))
    return rows

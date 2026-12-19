#!/usr/bin/env python3
"""Mock of PipeWire's org.pipewire.Telephony service, for testing tsbTelephony without a
phone. Run inside a private bus: dbus-run-session -- ./run-tests.sh

Behaviour:
  * one phone (ag0, address 11:22:33:44:55:66) is present from the start
  * 1.5 s after start an incoming call from +491701234567 ("Anna") rings
  * Answer -> active (and audio transport active), Hangup -> call removed
  * Dial(number) -> dialing, after 0.5 s alerting, after 1 s active
  * every received method call is printed to stdout as "CALL <path> <method> <args>"
"""
import sys
from gi.repository import Gio, GLib

ROOT = "/org/pipewire/Telephony"
AG = ROOT + "/ag0"
IF_AG = "org.pipewire.Telephony.AudioGateway1"
IF_TR = "org.pipewire.Telephony.AudioGatewayTransport1"
IF_CALL = "org.pipewire.Telephony.Call1"

XML_ROOT = """<node><interface name='org.freedesktop.DBus.ObjectManager'>
 <method name='GetManagedObjects'><arg name='o' direction='out' type='a{oa{sa{sv}}}'/></method>
 <signal name='InterfacesAdded'><arg type='o'/><arg type='a{sa{sv}}'/></signal>
 <signal name='InterfacesRemoved'><arg type='o'/><arg type='as'/></signal></interface></node>"""
XML_PROPS = """<interface name='org.freedesktop.DBus.Properties'>
 <method name='Get'><arg type='s' direction='in'/><arg type='s' direction='in'/><arg type='v' direction='out'/></method>
 <method name='GetAll'><arg type='s' direction='in'/><arg type='a{sv}' direction='out'/></method>
 <method name='Set'><arg type='s' direction='in'/><arg type='s' direction='in'/><arg type='v' direction='in'/></method>
 <signal name='PropertiesChanged'><arg type='s'/><arg type='a{sv}'/><arg type='as'/></signal></interface>"""
XML_AG = """<node><interface name='org.pipewire.Telephony.AudioGateway1'>
 <method name='Dial'><arg name='number' direction='in' type='s'/></method>
 <method name='SwapCalls'/><method name='ReleaseAndAnswer'/><method name='ReleaseAndSwap'/>
 <method name='HoldAndAnswer'/><method name='HangupAll'/><method name='CreateMultiparty'/>
 <method name='SendTones'><arg name='tones' direction='in' type='s'/></method>
 <property name='Address' type='s' access='read'/>
 <property name='SpeakerVolume' type='y' access='readwrite'/>
 <property name='MicrophoneVolume' type='y' access='readwrite'/></interface>
 <interface name='org.pipewire.Telephony.AudioGatewayTransport1'>
 <property name='State' type='s' access='read'/><property name='Codec' type='y' access='read'/>
 <property name='RejectSCO' type='b' access='readwrite'/><method name='Activate'/></interface>
 <interface name='org.freedesktop.DBus.ObjectManager'>
 <method name='GetManagedObjects'><arg name='o' direction='out' type='a{oa{sa{sv}}}'/></method></interface>
 """ + XML_PROPS + "</node>"
XML_CALL = """<node><interface name='org.pipewire.Telephony.Call1'>
 <method name='Answer'/><method name='Hangup'/>
 <property name='LineIdentification' type='s' access='read'/><property name='IncomingLine' type='s' access='read'/>
 <property name='Name' type='s' access='read'/><property name='Multiparty' type='b' access='read'/>
 <property name='State' type='s' access='read'/></interface>""" + XML_PROPS + "</node>"

bus = None
ag_props = {IF_AG: {"Address": GLib.Variant("s", "11:22:33:44:55:66"),
                    "SpeakerVolume": GLib.Variant("y", 10), "MicrophoneVolume": GLib.Variant("y", 12)},
            IF_TR: {"State": GLib.Variant("s", "idle"), "Codec": GLib.Variant("y", 2),
                    "RejectSCO": GLib.Variant("b", False)}}
calls = {}   # path -> {"props": {...}, "reg": id}
counter = [0]


def log(*a):
    print(*a, flush=True)


def emit(path, iface, member, params):
    bus.emit_signal(None, path, iface, member, params)


def set_prop(path, iface, name, value):
    if path == AG:
        ag_props[iface][name] = value
    else:
        calls[path]["props"][name] = value
    emit(path, "org.freedesktop.DBus.Properties", "PropertiesChanged",
         GLib.Variant("(sa{sv}as)", (iface, {name: value}, [])))


def managed():
    objs = {AG: {k: dict(v) for k, v in ag_props.items()}}
    for p, c in calls.items():
        objs[p] = {IF_CALL: dict(c["props"])}
    return objs


def add_call(number, name, state):
    counter[0] += 1
    path = AG + "/call%d" % counter[0]
    props = {"LineIdentification": GLib.Variant("s", number), "IncomingLine": GLib.Variant("s", ""),
             "Name": GLib.Variant("s", name), "Multiparty": GLib.Variant("b", False),
             "State": GLib.Variant("s", state)}
    node = Gio.DBusNodeInfo.new_for_xml(XML_CALL)
    reg = bus.register_object(path, node.interfaces[0], on_call, None, None)
    reg2 = bus.register_object(path, node.interfaces[1], on_call, None, None)
    calls[path] = {"props": props, "reg": [reg, reg2]}
    emit(ROOT, "org.freedesktop.DBus.ObjectManager", "InterfacesAdded",
         GLib.Variant("(oa{sa{sv}})", (path, {IF_CALL: props})))
    log("EVENT call added", path, state)
    return path


def remove_call(path):
    c = calls.pop(path, None)
    if not c:
        return
    set_prop_silent = None
    for r in c["reg"]:
        bus.unregister_object(r)
    emit(ROOT, "org.freedesktop.DBus.ObjectManager", "InterfacesRemoved",
         GLib.Variant("(oas)", (path, [IF_CALL])))
    log("EVENT call removed", path)
    if not calls:
        set_prop(AG, IF_TR, "State", GLib.Variant("s", "idle"))


def activate(path):
    if path in calls:
        set_prop(path, IF_CALL, "State", GLib.Variant("s", "active"))
        set_prop(AG, IF_TR, "State", GLib.Variant("s", "active"))


def on_root(conn, sender, path, iface, method, params, inv):
    if method == "GetManagedObjects":
        inv.return_value(GLib.Variant("(a{oa{sa{sv}}})", (managed(),)))


def on_ag(conn, sender, path, iface, method, params, inv):
    log("CALL", path, method, params.unpack())
    if iface == "org.freedesktop.DBus.ObjectManager":
        objs = {p: {IF_CALL: dict(c["props"])} for p, c in calls.items()}
        inv.return_value(GLib.Variant("(a{oa{sa{sv}}})", (objs,)))
        return
    if iface == "org.freedesktop.DBus.Properties":
        if method == "Get":
            i, n = params.unpack()
            inv.return_value(GLib.Variant("(v)", (ag_props[i][n],)))
        elif method == "GetAll":
            inv.return_value(GLib.Variant("(a{sv})", (ag_props[params.unpack()[0]],)))
        elif method == "Set":
            i, n, v = params.unpack()
            set_prop(AG, i, n, GLib.Variant("y", v) if n.endswith("Volume") else GLib.Variant("b", v))
            inv.return_value(None)
        return
    if method == "Dial":
        number = params.unpack()[0]
        p = add_call(number, "", "dialing")
        GLib.timeout_add(500, lambda: (set_prop(p, IF_CALL, "State", GLib.Variant("s", "alerting")) if p in calls else None) and False)
        GLib.timeout_add(1000, lambda: (activate(p)) and False)
        inv.return_value(None)
    elif method == "HangupAll":
        for p in list(calls):
            remove_call(p)
        inv.return_value(None)
    elif method == "HoldAndAnswer":
        for p, c in calls.items():
            st = c["props"]["State"].unpack()
            if st == "active":
                set_prop(p, IF_CALL, "State", GLib.Variant("s", "held"))
            elif st in ("held", "waiting", "incoming"):
                activate(p)
        inv.return_value(None)
    elif method == "Activate":
        set_prop(AG, IF_TR, "State", GLib.Variant("s", "active"))
        inv.return_value(None)
    else:
        inv.return_value(None)


def on_call(conn, sender, path, iface, method, params, inv):
    log("CALL", path, method, params.unpack())
    if iface == "org.freedesktop.DBus.Properties":
        if method == "GetAll":
            inv.return_value(GLib.Variant("(a{sv})", (calls[path]["props"],)))
        elif method == "Get":
            inv.return_value(GLib.Variant("(v)", (calls[path]["props"][params.unpack()[1]],)))
        else:
            inv.return_dbus_error("org.freedesktop.DBus.Error.PropertyReadOnly", "read only")
        return
    if method == "Answer":
        st = calls[path]["props"]["State"].unpack()
        if st not in ("incoming", "waiting"):
            inv.return_dbus_error("org.pipewire.Telephony.Error.InvalidState", "not ringing")
            return
        activate(path)
        inv.return_value(None)
    elif method == "Hangup":
        inv.return_value(None)
        GLib.timeout_add(50, lambda: remove_call(path) and False)


def on_bus(conn, name):
    global bus
    bus = conn
    bus.register_object(ROOT, Gio.DBusNodeInfo.new_for_xml(XML_ROOT).interfaces[0], on_root, None, None)
    node = Gio.DBusNodeInfo.new_for_xml(XML_AG)
    for i in node.interfaces:
        bus.register_object(AG, i, on_ag, None, None)


def on_name(conn, name):
    log("READY")
    GLib.timeout_add(1500, lambda: add_call("+491701234567", "Anna", "incoming") and False)


Gio.bus_own_name(Gio.BusType.SESSION, "org.pipewire.Telephony", Gio.BusNameOwnerFlags.NONE,
                 on_bus, on_name, lambda c, n: (log("NAME LOST"), sys.exit(1)))
GLib.timeout_add_seconds(int(sys.argv[1]) if len(sys.argv) > 1 else 60, lambda: sys.exit(0))
GLib.MainLoop().run()

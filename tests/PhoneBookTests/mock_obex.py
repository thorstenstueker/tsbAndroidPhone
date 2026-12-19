#!/usr/bin/env python3
"""Mock of BlueZ's org.bluez.obex (phone book access), for a private session bus.
Addresses: 11:22:33:44:55:66 works, 00:00:00:00:00:01 refuses the access,
00:00:00:00:00:02 breaks off the transfer. Prints what it was asked for."""
import os, sys, tempfile
from gi.repository import Gio, GLib

XML = """<node><interface name='org.bluez.obex.Client1'>
<method name='CreateSession'><arg type='s' direction='in'/><arg type='a{sv}' direction='in'/><arg type='o' direction='out'/></method>
<method name='RemoveSession'><arg type='o' direction='in'/></method></interface>
<interface name='org.bluez.obex.PhonebookAccess1'>
<method name='Select'><arg type='s' direction='in'/><arg type='s' direction='in'/></method>
<method name='PullAll'><arg type='s' direction='in'/><arg type='a{sv}' direction='in'/><arg type='o' direction='out'/><arg type='a{sv}' direction='out'/></method>
</interface></node>"""
CARDS = ("BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Zoë Älter\\, Dr.\r\nN:Älter;Zoë;;Dr.;\r\nTEL;TYPE=CELL:+49 171 1234567\r\n"
         "TEL;TYPE=CELL:0171 1234567\r\nTEL;TYPE=WORK,VOICE:05263/93811-50\r\nORG:Muster\\; Söhne;Labor\r\nEND:VCARD\r\n"
         "BEGIN:VCARD\r\nVERSION:3.0\r\nN:Berg;Anna;;;\r\nFN:\r\nitem1.TEL;TYPE=HOME:0049 30 5550\r\n 123\r\nEND:VCARD\r\n"
         "BEGIN:VCARD\r\nVERSION:2.1\r\nFN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:J=C3=BCrgen =\r\nGro=C3=9F\r\n"
         "TEL;CELL;PREF:+43 660 1112223\r\nEND:VCARD\r\n"
         "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Nur Mail\r\nEND:VCARD\r\n")
IF_T = "org.bluez.obex.Transfer1"
bus, state = None, {}


def status(path, value):
    bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                    GLib.Variant("(sa{sv}as)", (IF_T, {"Status": GLib.Variant("s", value)}, [])))
    return False


def call(conn, sender, path, iface, method, params, inv):
    a = params.unpack()
    print(method, a, flush=True)
    if method == "CreateSession":
        state["addr"] = a[0]
        if a[0].endswith("01"):
            inv.return_dbus_error("org.bluez.obex.Error.Failed", "Forbidden")
        else:
            inv.return_value(GLib.Variant("(o)", ("/org/bluez/obex/client/session0",)))
    elif method == "PullAll":
        fd, name = tempfile.mkstemp()
        os.write(fd, CARDS.encode()); os.close(fd)
        print("FILE", name, flush=True)
        t = path + "/transfer0"
        inv.return_value(GLib.Variant("(oa{sv})", (t, {"Status": GLib.Variant("s", "queued"), "Filename": GLib.Variant("s", name)})))
        GLib.timeout_add(20, status, t, "active")
        GLib.timeout_add(60, status, t, "error" if state["addr"].endswith("02") else "complete")
    else:
        inv.return_value(None)


def on_bus(conn, name):
    global bus
    bus = conn
    i = Gio.DBusNodeInfo.new_for_xml(XML).interfaces
    bus.register_object("/org/bluez/obex", i[0], call, None, None)
    bus.register_object("/org/bluez/obex/client/session0", i[1], call, None, None)


Gio.bus_own_name(Gio.BusType.SESSION, "org.bluez.obex", Gio.BusNameOwnerFlags.NONE, on_bus,
                 lambda c, n: print("READY", flush=True), lambda c, n: sys.exit(1))
GLib.timeout_add_seconds(int(sys.argv[1]) if len(sys.argv) > 1 else 30, lambda: sys.exit(0))
GLib.MainLoop().run()

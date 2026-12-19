# Telefon verbinden

tsbPhone macht den PC zur **Bluetooth-Freisprecheinrichtung** für das Android-Telefon, so wie
eine Freisprechanlage im Auto. Das Telefon behält den Anruf und das Mobilfunknetz. Der PC
steuert den Anruf und überträgt den Ton über Bluetooth.

Kurz: **einmal koppeln**, in tsbPhone **„Verbinden“** drücken, fertig. Danach verbindet sich
das Telefon meist von selbst, sobald es in Reichweite ist.

## 1. Voraussetzungen

| Was | Prüfen mit |
|---|---|
| Bluetooth am PC (eingebaut oder USB-Stick) | `bluetoothctl show` zeigt einen Controller mit `Powered: yes` |
| PipeWire **1.4 oder neuer** mit WirePlumber (getestet: 1.6.12 / 0.5.19, Fedora 44) | `pipewire --version` |
| Der Telefonie-Dienst von PipeWire läuft | `busctl --user status org.pipewire.Telephony` (zeigt eine PID) |
| `pactl` (Paket `pulseaudio-utils`) | `pactl info` |

Die Pakete (`.rpm`, `.deb`) installieren alles Nötige als Abhängigkeit mit.

Falls `org.pipewire.Telephony` fehlt, ist PipeWire zu alt oder die Freisprech-Rolle (HFP „hands
free“) ausgeschaltet. Mit dieser Datei schaltet man sie ein:

```sh
mkdir -p ~/.config/wireplumber/wireplumber.conf.d
cat > ~/.config/wireplumber/wireplumber.conf.d/51-tsbphone-hfp.conf <<'CONF'
monitor.bluez.properties = {
  bluez5.roles = [ a2dp_sink a2dp_source bap_sink bap_source hsp_hs hsp_ag hfp_hf hfp_ag ]
  bluez5.hfphsp-backend = "native"
}
CONF
systemctl --user restart wireplumber pipewire pipewire-pulse
```

Wichtig ist `hfp_hf`, die Rolle „Freisprecheinrichtung“. Andere Bluetooth-Programme für
Freisprechen (z. B. oFono) sollten nicht gleichzeitig laufen.

## 2. Einmal koppeln

Koppeln geht in den Bluetooth-Einstellungen des Desktops, nicht in tsbPhone.

### KDE Plasma

1. *Systemeinstellungen → Bluetooth*: Bluetooth ist eingeschaltet.
2. **Am Telefon**: *Einstellungen → Verbundene Geräte → Neues Gerät koppeln*. Das Telefon
   sucht jetzt.
3. **Am PC**: *Gerät hinzufügen*, das Telefon auswählen.
4. Auf beiden Seiten erscheint dieselbe Zahl: auf beiden Seiten bestätigen.
5. Am Telefon die Fragen nach **Kontakten und Anrufliste** erlauben. Ohne diese Erlaubnis
   kann es sein, dass tsbPhone nur die Nummer zeigt und nicht den Namen.

### GNOME

*Einstellungen → Bluetooth*. Solange diese Seite offen ist, ist der PC sichtbar. Dann am
Telefon koppeln wie oben.

### Ohne Oberfläche: `bluetoothctl`

Wenn das Telefon den PC nicht findet, ist der PC meist nicht **sichtbar**. So wird er für
10 Minuten sichtbar und koppelbar:

```sh
bluetoothctl power on
bluetoothctl pairable on
bluetoothctl discoverable-timeout 600
bluetoothctl discoverable on
```

Jetzt am Telefon koppeln und die Zahl bestätigen. Wird am PC nichts angezeigt, im Terminal
`bluetoothctl` öffnen, `agent on` und `default-agent` eingeben und die Frage dort mit `yes`
beantworten. Danach prüfen:

```sh
bluetoothctl devices Paired
bluetoothctl info AA:BB:CC:DD:EE:FF   # die Adresse des Telefons
```

`info` muss `Paired: yes` zeigen und bei den UUIDs **„Handsfree Audio Gateway“**. Diesen
Dienst bietet das Telefon an, und tsbPhone nutzt ihn.

### Am Telefon prüfen

*Einstellungen → Verbundene Geräte →* ⚙ neben dem PC: **„Telefonanrufe“** (je nach
Hersteller „Anrufe“, „Telefonaudio“ oder „Freisprechen“) muss eingeschaltet sein. „Medien-Audio“
ist für tsbPhone nicht nötig.

## 3. Verbinden in tsbPhone

1. tsbPhone starten. Oben im Auswahlfeld stehen alle gekoppelten Geräte. Steht dort „(kein
   gekoppeltes Telefon)“, auf **Suchen** klicken; das liest die Liste neu ein.
2. Das Telefon auswählen und auf **Verbinden** klicken. tsbPhone markiert das Telefon als
   *vertrauenswürdig* (damit es sich später ohne Rückfrage wieder verbindet) und verbindet den
   Freisprech-Dienst. Das dauert einige Sekunden.
3. Darunter steht **„Bereit“**, im Auswahlfeld „– verbunden“ und im Protokoll unten
   `phone connected: <Name>`. Ab jetzt laufen alle Anrufe des Telefons über den PC.

tsbPhone merkt sich das zuletzt gewählte Telefon. Ist es beim Start schon verbunden, zum
Beispiel weil es sich selbst verbunden hat, ist tsbPhone sofort bereit.

**Trennen** beendet die Verbindung. Das Telefon telefoniert dann wieder selbst.

## 4. Telefonieren

- **Anrufen**: Nummer eintippen (Tastatur oder Ziffernfeld), dann *Anrufen* oder Enter.
  Ein Doppelklick in der Anrufliste übernimmt die Nummer.
- **Eingehender Anruf**: Klingelton und Desktop-Benachrichtigung mit *Annehmen*/*Ablehnen*.
- **Kontakte**: Rechts auf *Laden* klicken. Das Telefon fragt einmal, ob der PC die Kontakte
  lesen darf. Danach zeigt tsbPhone bei Anrufen den Namen; suchen geht nach Name oder Nummer,
  ein Doppelklick übernimmt die Nummer. Nach dem ersten Laden aktualisiert tsbPhone die Liste
  beim Verbinden selbst, höchstens alle 12 Stunden. Am Telefon wird nie etwas geändert.
- **Im Gespräch**: Ziffern senden Tonwahl (z. B. für Sprachmenüs). Dazu kommen *Mikrofon
  stumm*, *Halten / Wechseln* (bei zwei Gesprächen wird gewechselt), *Auflegen*.
- **Ton**: Lautsprecher und Mikrofon des PCs sind wählbar, ebenso die Lautstärken. Die
  Pegelanzeigen zeigen, ob Ton fließt. **Echo-Unterdrückung** einschalten, wenn man
  Lautsprecher statt Headset benutzt und der Partner sich selbst hört.

Der Ton geht nur über den PC, solange die Bluetooth-Verbindung steht. Am Telefon kann man den
Ton während des Gesprächs jederzeit zurückholen (Audio-Auswahl im Anrufbildschirm).

### Über sipgate telefonieren

1. Bei sipgate unter *Registrierung* stehen **SIP-ID** und **SIP-Passwort**. In tsbPhone unten
   rechts eintragen und *Anmelden*. Das Passwort liegt danach im Passwortspeicher des Desktops
   (KWallet, GNOME-Schlüsselbund), nicht in einer Datei von tsbPhone.
2. *Anrufe über sipgate statt über das Handy* wählt die Leitung für ausgehende Anrufe.
   Eingehende Anrufe klingeln immer von beiden.
3. Beim Beenden meldet sich tsbPhone ab. Eine Rufumleitung „nicht angemeldet“ bei sipgate greift
   dann sofort.

**Notruf:** Ist der PC aus oder das Internet gestört, kann man über sipgate nicht telefonieren. Für
110 und 112 das Handy benutzen.

## 5. Wenn es nicht geht

| Problem | Ursache und Abhilfe |
|---|---|
| Telefon findet den PC nicht | PC ist nicht sichtbar: Bluetooth-Einstellungen offen lassen oder `bluetoothctl discoverable on` (oben). |
| „Verbinden“ schlägt fehl | Am Telefon „Telefonanrufe“ für den PC einschalten. Bluetooth am Telefon einmal aus- und einschalten. Hilft das nicht: Kopplung auf beiden Seiten löschen und neu koppeln. |
| Verbunden, aber tsbPhone meldet „Kein Telefon verbunden.“ | `busctl --user tree org.pipewire.Telephony` muss `/org/pipewire/Telephony/ag…` zeigen. Fehlt es: Abschnitt 1 (`hfp_hf`), danach Telefon trennen und neu verbinden. |
| Anruf geht, aber kein Ton | Unter *Ton* das richtige Mikrofon und den richtigen Lautsprecher wählen. `pactl list short sources \| grep bluez` muss während des Anrufs ein `bluez_input…` zeigen. Am Telefon prüfen, ob der Ton auf „Bluetooth“ steht. |
| Ton blechern oder schmal | Das Telefon hat Schmalband (CVSD, 8 kHz) gewählt; tsbPhone zeigt den Codec an. Breitband (mSBC, 16 kHz) hängt von Telefon und Bluetooth-Adapter ab. |
| Kontakte werden nicht geladen | Am Telefon: *Bluetooth →* ⚙ neben dem PC *→ Kontaktfreigabe* (auch „Kontakte und Anrufliste“) einschalten. Am PC muss das Paket `bluez-obexd` installiert sein. |
| Partner hört sich selbst | *Echo-Unterdrückung* einschalten oder ein Headset benutzen. |
| Auto oder Kopfhörer übernimmt Anrufe | Ein Telefon spricht immer nur mit einer Freisprecheinrichtung: das andere Gerät trennen. |

Protokoll und Einstellungen liegen in `~/.config/tsbPhone/` (`tsbPhone.log`, `settings.json`,
`history.json`, `contacts.json`). Für Fehlerberichte bitte `tsbPhone.log` anhängen.

## 6. Wie das technisch zusammenhängt

```
Android-Telefon ──Bluetooth HFP──► BlueZ ──► PipeWire (bluez5, Rolle hfp_hf)
                                               ├─ D-Bus org.pipewire.Telephony  ◄── tsbTelephony (Anrufe steuern)
                                               └─ Knoten bluez_input / bluez_output ◄── CallAudio (Ton ⇄ Lautsprecher/Mikrofon)
BlueZ org.bluez (System-Bus) ◄── BluetoothPhones (Liste, Verbinden, Trennen)
```

Android lässt normale Apps nicht an den Ton von Telefonaten heran. Deshalb braucht tsbPhone
keine App auf dem Telefon: Das Freisprech-Profil ist genau dafür gemacht und wird von jedem
Android-Telefon unterstützt.

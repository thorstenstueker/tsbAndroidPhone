# tsbAndroidPhone – Telefonieren mit dem Android-Telefon am Linux-Desktop

Mit **tsbPhone** nimmt man Anrufe des Android-Telefons am Linux-Desktop an, führt sie und
startet sie selbst, mit Mikrofon und Lautsprecher (oder Headset) des PCs. Der PC wird dazu
zur Bluetooth-Freisprecheinrichtung. Auf dem Telefon muss **keine App** installiert werden.

Alles ist in **tsbNeoBasic** geschrieben. Die Bausteine (`lib/`) sind Quelltext-Bibliotheken,
die man in jedes tsbNeoBasic-Projekt einbinden kann.

## Installation (Linux x86-64)

Die Pakete gibt es unter [Releases](https://github.com/thorstenstueker/tsbAndroidPhone/releases):

```sh
sudo dnf install ./tsbphone-1.1.0-1.x86_64.rpm        # Fedora, openSUSE, RHEL-Familie
sudo apt install ./tsbphone_1.1.0-1_amd64.deb         # Debian 13, Ubuntu 25.04 und neuer
```

Danach steht **tsbPhone** im Startmenü. Voraussetzung ist PipeWire 1.4 oder neuer mit
seinem Telefonie-Dienst. Die Pakete ziehen alle Abhängigkeiten nach.

**➜ Koppeln und Verbinden des Telefons: [docs/VERBINDEN.md](docs/VERBINDEN.md)**

Zu jedem Release gehört eine **SBOM** im Format CycloneDX 1.6 (`tsbphone-<version>.cdx.json`;
eine Kopie liegt nach der Installation unter `/usr/share/doc/tsbphone/sbom.cdx.json`). Sie
erfüllt die Anforderungen des EU Cyber Resilience Act (Felder nach BSI TR-03183-2) und
enthält:

- das Programm mit Version, Lizenz und SHA-512,
- die vier Bibliotheken dieses Repos,
- die statisch gelinkte tsbNeoBasic-Laufzeit mit allen Rust-Crates (Version, Lizenz,
  Autoren, SHA-512),
- die Systembibliotheken und Dienste, die zur Laufzeit gebraucht werden.

`SHA512SUMS` enthält die Prüfsummen aller Dateien des Releases.

## Lizenz

[MIT](LICENSE). Die statisch gelinkten Rust-Crates stehen unter ihren eigenen Lizenzen
(MIT, Apache-2.0 und verwandte), siehe SBOM.

## Architektur

```
 Android-Telefon  ──Bluetooth HFP──►  BlueZ + PipeWire (Rolle hfp_hf)
                                        │                    │
                     Anrufsteuerung (D-Bus)            Gesprächs-Audio (SCO)
                  org.pipewire.Telephony / org.ofono    bluez_input / bluez_output
                                        │                    │
                               tsbTelephony             tsbMultimedia
                                        └──────── tsbPhone ─────────┘
```

* **Warum Bluetooth-Freisprechen (HFP)?** Android erlaubt normalen Apps seit Version 10
  keinen Zugriff auf das Gesprächs-Audio. Der einzige Weg ohne Root ist, dass der PC sich
  wie eine Freisprecheinrichtung im Auto verhält. Eine App auf dem Telefon ist dafür
  nicht nötig.
* Ab Version 1.4 übernimmt PipeWire die Bluetooth-Seite (RFCOMM, SCO, mSBC/CVSD). Es stellt die
  Anrufsteuerung als D-Bus-Dienst `org.pipewire.Telephony` bereit, auf Wunsch auch
  ofono-kompatibel. Getestet mit PipeWire 1.6.12 (Fedora 44).
* Das Gesprächs-Audio erscheint als normale Quelle und Senke. `tsbMultimedia` verbindet sie
  mit Mikrofon und Lautsprecher: zwei `AudioBridge`s.

## tsbMultimedia (`lib/tsbMultimedia`)

Audio für tsbNeoBasic unter Linux über libpulse (PulseAudio oder PipeWire über
pipewire-pulse). Es werden nur `Declare`s verwendet, keine Änderungen an Compiler oder
Laufzeit.

| Item | Zweck |
|---|---|
| `AudioBuffer` | Audio im Speicher (16 Bit, verschränkt): Slice, Append, MixIn, Gain, Fades, Peak/RMS, Kanäle wandeln, Abtastrate wandeln (gefensterter Sinc-Filter) |
| `AudioOutput` | Wiedergabe-Stream auf ein Gerät: Warteschlange, `NeedData`, `Drain`/`Drained`, Pause, Flush, Gain, Mute, `MediaRole` |
| `AudioInput` | Aufnahme-Stream von einem Gerät: `DataAvailable(buf)`, Level, Gain, Mute |
| `AudioBridge` | Eingang → Ausgang live, mit begrenzter Verzögerung (Drift wird verworfen statt angestaut) |
| `AudioPlayer` | Puffer oder WAV-Datei abspielen, auch in Schleife (Klingelton), `Finished` |
| `AudioRecorder` | Aufnahme in einen `AudioBuffer`, optional mit Höchstdauer |
| `AudioDevices`, `AudioDeviceInfo` | Geräteliste, Standardgeräte, Bluetooth-Geräte nach Adresse (über `pactl -f json`) |
| `ToneGenerator` | Sinus- und Doppeltöne, DTMF, Klingeltöne (Chime, Classic, Digital, Melody), Freiton, Besetzt, Anklopfen, Wählton |
| `WaveFile` | WAV lesen (PCM 8/16/24/32, Float 32/64, A-law, µ-law, Extensible) und schreiben (PCM 16) |
| `AudioSystem`, `PulseAPI`, `AudioPumpTimer`, `AudioPumpClient` | Verbindung zum Soundserver und libpulse-Declares (intern) |

### Einbinden

Ein tsbNeoBasic-Projekt übernimmt alle `.tsbnb`-Dateien unterhalb seines Ordners.
Symbolische Links werden dabei verfolgt. Für die Bibliothek reicht also entweder ein Link

```sh
ln -s /pfad/zu/phoneAndroid/lib/tsbMultimedia MeinProjekt/tsbMultimedia
```

oder eine Kopie des Ordners. Voraussetzungen zur Laufzeit: `libpulse.so.0`, ein laufender
PulseAudio- oder PipeWire-Server und für `AudioDevices` das Programm `/usr/bin/pactl`.

### Beispiele

```basic
' Klingelton in Schleife
Dim ring As New AudioPlayer
ring.Looping = True
Call ring.Play(ToneGenerator.RingTone(ToneGenerator.RingStyle.Chime))
' … später
ring.Stop

' Gespräch: Telefon ↔ PC
Dim bt As AudioDeviceInfo = AudioDevices.BluetoothInput("AA:BB:CC:DD:EE:FF")
Dim fromPhone As New AudioBridge
fromPhone.InputDevice = bt.Name          ' Ton vom Telefon …
Call fromPhone.Start                     ' … auf den Standard-Lautsprecher
Dim toPhone As New AudioBridge
toPhone.OutputDevice = AudioDevices.BluetoothOutput("AA:BB:CC:DD:EE:FF").Name
Call toPhone.Start                       ' Standard-Mikrofon → Telefon
toPhone.Mute = True                      ' Stummschalten
```

### Wichtige Eigenschaften der Umsetzung

* **Kein Blockieren, keine Callbacks.** tsbNeoBasic kann keine Callbacks an C übergeben,
  und ein blockierender nativer Aufruf hält alle Threads an. Deshalb wird die asynchrone
  libpulse-API nur abgefragt (`pa_mainloop_iterate` ohne Warten, Stream- und
  Operationszustände). Ein Timer (`AudioPumpTimer`, 10 ms) auf dem Hauptthread treibt das
  an. Konsolenprogramme müssen dafür `App.DoEvents` aufrufen.
* **`prebuf = 0`** bei der Wiedergabe: Mit dem Standardwert pausiert der Server bei jeder
  kurzen Unterversorgung, bis der Puffer wieder voll ist. Ein Live-Stream fällt dabei
  hinter die Echtzeit zurück. Gemessen: bei 40 ms Latenz gingen ohne den Fix 22 % des
  Audios verloren, mit dem Fix 0 Frames.
* **Klingelton mit Rolle `phone`, nicht `event`.** `event`-Streams bekommen die Lautstärke der
  Benachrichtigungstöne des Desktops. Die kann über 100 % liegen (KDE: 150 % = +10,6 dB) und
  übersteuert dann.
* **Unbekannte Geräte werden abgelehnt.** PipeWire leitet einen Stream für ein unbekanntes
  Gerät stillschweigend auf das Standardgerät um. `Open` prüft das tatsächliche Gerät.

## Tests und Demo

```sh
T=~/Schreibtisch/tsbNeoBasic-linux-x64/tsbneobasic     # tsbneobasic 27.0.0
$T run tests/MultimediaTests/MultimediaTests.tsbnbproj        # 58 Tests ohne Soundgerät
tests/MultimediaTests/build/linux-x64/multimediatests --live  # +20 Tests mit echten Geräten
$T build examples/AudioDemo/AudioDemo.tsbnbproj
examples/AudioDemo/build/linux-x64/audiodemo devices | ring melody | dtmf 0800123 | record 5 a.wav | play a.wav | loopback 10
```

Die Tests prüfen unter anderem: Resampling (Frequenz, Amplitude, Anti-Aliasing per
Goertzel), alle WAV-Formate, G.711-Referenzwerte, alle 16 DTMF-Tasten per
Goertzel-Erkennung, Abspielen mit `Finished`, Aufnahme mit Höchstdauer, Echtzeit der
Brücke und abgelehnte unbekannte Geräte.

## tsbDBus (`lib/tsbDBus`)

D-Bus-Client über libdbus-1. Auch er arbeitet nur abfragend: Antworten ordnet er über die
Seriennummer selbst zu, ohne libdbus-Callbacks.
`DBusConnection` (Send/asynchron, Call/kurz wartend, AddMatch, Signale), `DBusMessage`
(Strings, Zahlen, Variants, `as`, `a{sv}`), `DBusValue` (Baum mit Lookup und Unwrap),
`DesktopNotifier` (Benachrichtigungen mit Knöpfen, ohne Shell).

## tsbTelephony (`lib/tsbTelephony`)

`TelephonyService` (org.pipewire.Telephony: Telefone, Anrufe, Ereignisse), `PhoneGateway`
(Dial, SendTones, HangupAll, HoldAndAnswer, Lautstärken, Audio-Zustand und Codec),
`PhoneCall` (Answer, Hangup, Nummer, Name, Zustand, Dauer), `CallAudio` (Bluetooth ↔
Lautsprecher/Mikrofon, optional mit Echo-Unterdrückung), `BluetoothPhones` (BlueZ:
gekoppelte Telefone, Verbinden, Trennen), `PhoneBook` (Kontakte des Telefons über Bluetooth
PBAP und `org.bluez.obex`: Laden, Suchen, Name zu einer Nummer, lokale Kopie),
`PhoneContact` (Nummernvergleich: `0171…` = `+49171…`), `VCardReader` (vCard 2.1 bis 4.0).

## tsbSip (`lib/tsbSip`)

SIP-Client für Internet-Telefonie (sipgate), ohne fremde Bibliothek. Braucht tsbMultimedia.

| Item | Zweck |
|---|---|
| `SipPhone`, `SipCall` | Anrufe: wählen, annehmen, ablehnen, auflegen, Tonwahl, Halten durch die Gegenseite. Ein Gespräch zur Zeit, weitere Anrufer hören „besetzt“ |
| `SipAccount` | Anmeldung über TLS: Erneuern, Wiederverbinden nach Netzausfall und Standby, bestätigtes Abmelden (damit die Rufumleitung des Anbieters sofort greift) |
| `SipAudio` | Mikrofon und Lautsprecher am Gespräch |
| `RtpSession`, `SrtpStream`, `Aes128`, `G711`, `SdpMedia` | Ton: RTP, immer mit SRTP verschlüsselt (AES_CM_128_HMAC_SHA1_80, Schlüssel per SDES), A-law und µ-law, Tonwahl nach RFC 4733 |
| `SipMessage`, `SipDigest`, `SipConnection` | Nachrichten, Passwortverfahren (MD5, SHA-256), Verbindung |

Unverschlüsselter Ton wird abgelehnt. AES, SRTP und die Passwortverfahren sind gegen die Testwerte
aus FIPS 197, RFC 3711, libsrtp, RFC 2617 und RFC 7616 geprüft. `tests/SipCheck` ruft mit einem
echten Konto an (Passwort aus dem Passwortspeicher), z. B. sipgates Testnummer 10000.

Noch offen: selbst halten, weiterverbinden, zweites Gespräch, Breitband-Ton.

## Die App (`apps/tsbPhone`)

Wähltastatur, Anrufen, Annehmen, Ablehnen und Auflegen, Halten/Wechseln, Stummschalten,
Geräte- und Pegelanzeige, Echo-Unterdrückung, Klingelton,
Benachrichtigung mit „Annehmen/Ablehnen“, Anrufliste, Kontakte des Telefons mit Suche und
Namensanzeige bei Anrufen, sipgate als zweite Leitung. Einstellungen, Anrufliste, Kontakte (nur für den Benutzer lesbar)
und Protokoll liegen in `~/.config/tsbPhone/`.

Das Fenster hat ein dunkles Glas-Thema: `GlassTheme` legt ein GTK-Stylesheet über das dunkle
Desktop-Thema und zeichnet die Glasflächen. Das Glas ist gemalt, der Desktop scheint nicht durch.

Aus dem Quelltext bauen (braucht den tsbNeoBasic-Compiler):

```sh
T=~/Schreibtisch/tsbNeoBasic-linux-x64/tsbneobasic
$T build apps/tsbPhone/tsbPhone.tsbnbproj --release
apps/tsbPhone/install-desktop-entry.sh        # Startmenü + Icons für diesen Benutzer (--remove entfernt)
```

Pakete und SBOM eines Releases baut `packaging/build-packages.sh`. Es braucht `podman`, weil
`rpmbuild` und `dpkg-deb` in Fedora- und Debian-Containern laufen. Das Ergebnis liegt in
`dist/`.

Logo: `apps/tsbPhone/Resources/tsbPhone.svg` (ab 48 px) und `tsbPhone-small.svg` (16–32 px),
dazu PNGs in allen Größen unter `Resources/hicolor`. Aktions-Icons liegen in
`Resources/icons` (SVG + PNG). Alles ist eigene Zeichnung. `IconButton` zeichnet Knöpfe
mit Icon selbst, weil `BevelButton.Icon` in der Linux-Laufzeit noch nicht dargestellt wird.

## Tests

| Test | Aufruf | Stand |
|---|---|---|
| tsbMultimedia | `tests/MultimediaTests` (`--live` mit Geräten) | 58 + 20 bestanden |
| tsbDBus | `tests/DBusTests` (`--notify`) | 15 bestanden |
| tsbTelephony gegen simuliertes Telefon | `dbus-run-session -- tests/TelephonyMock/run-tests.sh` | 35 bestanden |
| Telefonbuch gegen simulierten OBEX-Dienst | `dbus-run-session -- tests/PhoneBookTests/run-tests.sh` | 24 bestanden |
| tsbSip: Grundlagen und Anmeldung | `tests/SipTests/run-tests.sh` | 43 + 8 bestanden |
| tsbSip: Anrufe gegen simulierte Anlage | `tests/SipTests/run-call-tests.sh` | 22 + 4 bestanden |
| tsbSip mit echtem sipgate-Konto | `tests/SipCheck`, Anruf der 10000: Ton in beide Richtungen ok | 19.12.2026 |
| echtes Telefon | POCO X7 Pro gekoppelt, Anruf auf Faxnummer: Ton in beide Richtungen ok | 19.12.2026 |

## Für Compiler und Laufzeit gefunden

Alle Funde stehen in der Roadmap von tsbNeoBasic (`roadmap.md`, Abschnitt „Open“, 19.12.2026):
BevelButton ohne Icon, `Add` auf ein Nil-Array mit verspäteter Ausnahme, gewünschte Warnung bei
Namensverdeckung (Parameter `member` verdeckt Eigenschaft `Member`; das war die Ursache
des Fehlers in `DBusMessage.IsSignal`, kein Compilerfehler), klarere Meldung bei verdeckten
Funktionen, `Protected Declare`, Kommentare in `Computed`, Interface → `Object`,
`LastIndexOf`, falsch anschlagende Geheimnis-Warnung, zu breite `PopupMenu` unter GTK,
Callbacks aus C.

## Nächste Schritte

1. Ausführlicher Test mit echten Anrufen: eingehend, ausgehend, Ablehnen, Anklopfen,
   Halten, DTMF, Echo-Unterdrückung mit Lautsprechern.
2. Klären, warum der erste Testanruf nicht in der Anrufliste steht. Die App schreibt dazu
   jetzt ein Protokoll nach `~/.config/tsbPhone/tsbPhone.log`.
3. Prüfen, ob WirePlumber die Bluetooth-Geräte zusätzlich selbst verbindet (doppelter Ton?).

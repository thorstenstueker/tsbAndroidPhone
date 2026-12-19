# phoneAndroid – Telefonieren mit dem Android-Telefon am Linux-Desktop

Ziel: Anrufe des Android-Telefons am Linux-Desktop annehmen, führen und selbst starten,
mit Mikrofon und Lautsprecher (oder Headset) des PCs. Alles in **tsbNeoBasic**. Die
Bausteine sind Quelltext-Bibliotheken, die in jedes Projekt eingebunden werden können.
Sie sind **nicht** Teil des Preludes.

## Architektur

```
 Android-Telefon  ──Bluetooth HFP──►  BlueZ + PipeWire (Rolle hfp_hf)
                                        │                    │
                     Anrufsteuerung (D-Bus)            Gesprächs-Audio (SCO)
                  org.pipewire.Telephony / org.ofono    bluez_input / bluez_output
                                        │                    │
                               tsbTelephony (geplant)   tsbMultimedia  ◄── dieser Schritt
                                        └──────── Telefon-App (geplant) ┘
```

* **Warum Bluetooth-Freisprechen (HFP)?** Android erlaubt normalen Apps seit Version 10
  keinen Zugriff auf das Gesprächs-Audio. Der einzige Weg ohne Root ist, dass der PC sich
  wie eine Freisprecheinrichtung im Auto verhält. Eine App auf dem Telefon ist dafür
  nicht nötig.
* Ab Version 1.4 übernimmt PipeWire die Bluetooth-Seite (RFCOMM, SCO, mSBC/CVSD). Es stellt die
  Anrufsteuerung als D-Bus-Dienst `org.pipewire.Telephony` bereit, auf Wunsch auch
  ofono-kompatibel. Auf diesem Rechner läuft PipeWire 1.6.12, und der Dienst ist aktiv.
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
* **Unbekannte Geräte werden abgelehnt.** PipeWire leitet einen Stream für ein unbekanntes
  Gerät stillschweigend auf das Standardgerät um. `Open` prüft das tatsächliche Gerät.

## Tests und Demo

```sh
T=~/Schreibtisch/tsbNeoBasic-linux-x64/tsbneobasic     # tsbneobasic 27.0.0
$T run tests/MultimediaTests/MultimediaTests.tsbnbproj        # 57 Tests ohne Soundgerät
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
gekoppelte Telefone, Verbinden, Trennen).

## Die App (`apps/tsbPhone`)

Wähltastatur, Anrufen, Annehmen, Ablehnen und Auflegen, Halten/Wechseln, Stummschalten,
Geräte- und Pegelanzeige, Echo-Unterdrückung, Klingelton,
Benachrichtigung mit „Annehmen/Ablehnen“, Anrufliste. Einstellungen, Anrufliste und
Protokoll liegen in `~/.config/tsbPhone/`.

```sh
T=~/Schreibtisch/tsbNeoBasic-linux-x64/tsbneobasic
$T build apps/tsbPhone/tsbPhone.tsbnbproj --release
apps/tsbPhone/install-desktop-entry.sh        # Startmenü + Icons (--remove entfernt)
```

Logo: `apps/tsbPhone/Resources/tsbPhone.svg` (ab 48 px) und `tsbPhone-small.svg` (16–32 px),
dazu PNGs in allen Größen unter `Resources/hicolor`. Aktions-Icons liegen in
`Resources/icons` (SVG + PNG). Alles ist eigene Zeichnung. `IconButton` zeichnet Knöpfe
mit Icon selbst, weil `BevelButton.Icon` in der Linux-Laufzeit noch nicht dargestellt wird.

## Tests

| Test | Aufruf | Stand |
|---|---|---|
| tsbMultimedia | `tests/MultimediaTests` (`--live` mit Geräten) | 57 + 20 bestanden |
| tsbDBus | `tests/DBusTests` (`--notify`) | 15 bestanden |
| tsbTelephony gegen simuliertes Telefon | `dbus-run-session -- tests/TelephonyMock/run-tests.sh` | 35 bestanden |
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

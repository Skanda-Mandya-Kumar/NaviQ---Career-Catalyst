# NaviQ: independent proximity feedback and cloud vision

Prototype implementation for Arduino UNO Q, a USB UVC camera, Modulino Distance,
Modulino Vibro, and Bluetooth earphones. No API key is included. No key was
created by this session: the secure key-saving helper was unavailable.

## What runs where

| MCU: STM32U585 | MPU: Qualcomm/Linux |
| --- | --- |
| Reads Distance over Qwiic/Wire1 | Captures one USB camera photo |
| Drives Vibro over the same bus | Sends photo to OpenAI Responses API |
| Always runs, regardless of network | Describes visible people/objects and reads text |
| No Linux handshake or RouterBridge | Local eSpeak TTS plays to Bluetooth earphones |

MCU means microcontroller (not MCP). The UNO Q Arduino core uses Zephyr;
this Arduino sketch is independent of Linux application/network operation but
is not a literal bare-metal program. Both processors share board power/reset
conditions. This does not guarantee operation through board power loss, firmware
reflashing, MCU resets, or I2C faults. Confirm boot persistence on your board.

The MCU does not switch into a fallback mode: proximity feedback is ALWAYS on.
Loss of internet pauses only cloud descriptions. There is no communication
dependency between these two applications. Do not let a Linux app also own Wire1.

## 1. Connect and power the hardware

1. Power a USB-C hub with PD passthrough; connect its host cable to UNO Q USB-C.
   UNO Q needs a compatible 5 V / 3 A source; budget additional power for camera
   and hub and verify the hub's output specification.
2. Plug a Linux-compatible USB UVC camera into the hub's data port.
3. Connect UNO Q Qwiic -> Distance -> Vibro using Qwiic cables. The two ports on
   each node allow daisy chaining; a separate Modulino Hub is not needed.
4. Pair Bluetooth earphones with Linux on UNO Q, not with the MCU or your laptop.

## 2. Install and prove the MCU path first

Use Arduino IDE with the UNO Q board package and install Arduino_Modulino plus
its dependencies. Open `mcu/NaviQDistance/NaviQDistance.ino`, select UNO Q and
upload. This sketch deliberately does not call Bridge.begin or wait for Serial.

Move a target toward the Distance sensor. Demo vibration periods are 800 ms below
1000 mm, 400 ms below 700 mm, and 180 ms below 350 mm, with 100 ms pulses.
Calibrate these thresholds and mounting for your actual sensor and use case.
A short 60 ms pulse every 1.5 seconds plus blinking LED means sensor/actuator
startup failed or readings are missing. If Vibro itself fails, only LED feedback
is possible. After a startup sensor failure, correct the connection and reset MCU.
This prototype does not implement I2C recovery or a hardware watchdog.

Validate with Linux application stopped and Wi-Fi disabled. Do not proceed until
proximity vibration works independently. A single forward sensor cannot detect
all obstacles, drop-offs, or hazards. Cloud descriptions may be delayed or wrong;
this prototype is not a substitute for a mobility aid or a safety system.

## 3. Prepare Linux

Copy this extracted folder to `~/naviq` ON THE UNO Q. Run the following on that
board, in its normal logged-in user session (not a root audio session):

```bash
sudo apt update
sudo apt install python3 ffmpeg v4l-utils espeak-ng pulseaudio-utils bluez
v4l2-ctl --list-devices
pactl info
```

This implementation uses PulseAudio-compatible `pactl`/`paplay`. On a PipeWire
desktop, pipewire-pulse supplies compatibility. If `pactl info` fails, configure
the board image's user audio server before proceeding. Bluetooth A2DP support
requires the matching Bluetooth audio backend (typically libspa-0.2-bluetooth for
PipeWire, or pulseaudio-module-bluetooth for PulseAudio). Do not install competing
audio servers blindly. `pactl info` identifies the running server. Bluetooth
audio support must be verified on your particular UNO Q image.

Pair via the desktop Bluetooth settings, or interactively:

```text
bluetoothctl
power on
agent on
default-agent
scan on
pair YOUR_EARPHONE_MAC
trust YOUR_EARPHONE_MAC
connect YOUR_EARPHONE_MAC
scan off
quit
```

Put earphones in pairing mode first. Select the A2DP playback profile in audio
settings. Then run `pactl list short sinks`. Your earphones must appear with a
name starting `bluez_output.` or `bluez_sink.`. The program refuses other sinks,
uses an explicit device, and disables automatic stream movement to a speaker.
If multiple Bluetooth sinks exist, set NAVIQ_AUDIO_SINK to the exact one wanted.

Test speech before any cloud call:

```bash
espeak-ng -w /tmp/naviq-test.wav 'NaviQ earphone test'
paplay --dont-move --device=YOUR_EXACT_BLUEZ_SINK /tmp/naviq-test.wav
rm /tmp/naviq-test.wav
```

## 4. Configure the credential privately on UNO Q

Create your NaviQ project key in OpenAI Platform if you have not already done
so. Keep it on the board, outside the code folder; do not send it in chat, commit
it to git, or include it in this ZIP. The code uses the key's project automatically;
it does not require your user/owner ID, project ID, or organization ID.

```bash
install -d -m 700 ~/.config/naviq
touch ~/.config/naviq/environment
chmod 600 ~/.config/naviq/environment
nano ~/.config/naviq/environment
```

In that private file, set these values without `export`:

```text
OPENAI_API_KEY=YOUR_PRIVATE_KEY
NAVIQ_CAMERA=/dev/video0
NAVIQ_MODEL=gpt-4.1-mini
NAVIQ_AUDIO_SINK=YOUR_EXACT_BLUEZ_SINK
```

Choose the actual video capture node from v4l2-ctl; some cameras expose metadata
nodes as well. Prefer a stable `/dev/v4l/by-id/...` path where available. The
selected model supports image input and Responses. Availability and usage depend
on your project permissions and API billing. Do not hardcode the secret in Python
or the MCU sketch. No secrets are written by the supplied application.

## 5. Run one photo, then continuous operation

```bash
cd ~/naviq
set -a
. ~/.config/naviq/environment
set +a
python3 mpu/naviq.py --once
python3 mpu/naviq.py --interval 10
```

The first command takes one photo, analyzes it, and speaks the answer. Continuous
mode waits 10 seconds AFTER each completed capture/analysis/playback cycle before
starting the next. This is not 10 fps or guaranteed 10-second latency. Each online
photo is a billable API request. Increase the interval to reduce usage.

For on-demand photos instead, run `python3 mpu/naviq.py --interval 0` and send
`kill -USR1 PID` from another terminal. Replace PID with that Python process ID.
This is a software trigger; no physical button is wired in this version. Triggers
coalesce while busy; the app never builds a queue of old photos.

The default API socket timeout is 8 seconds. Descriptions older than 12 seconds
at completion are discarded. These are prototype settings, not a realtime
deadline guarantee. Text needs readable framing and enough light; long text is
limited to 60 words in the prompt. People are described, not identified.

## 6. Optional user service

After foreground operation works:

```bash
mkdir -p ~/.config/systemd/user
cp ~/naviq/mpu/naviq.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now naviq.service
journalctl --user -u naviq.service -f
```

The service retries when camera, earphones, or network are unavailable. It does
not require network-online to start. For operation without a logged-in session,
your UNO Q user audio server, Bluetooth reconnection and user-service persistence
need to be configured for that board image and tested after a cold boot. Merely
enabling this unit does not guarantee those components start at power-on.

## Failure behavior and acceptance checks

| Test | Expected result |
| --- | --- |
| Internet available + earphones connected | Fresh photo, description/text spoken |
| Wi-Fi disabled or DNS/API unreachable | Cloud request fails; fresh retry after backoff; vibration continues |
| Wi-Fi restored | Next retry captures a NEW photo; no stored outage backlog |
| Wrong key/model, 401/403/404 | Log HTTP code; pause retries 120 seconds; vibration continues |
| Rate limit/quota 429 | Bounded backoff; check API billing if persistent |
| Earphones disconnected | No new capture/upload; no speaker fallback |
| Earphones disappear after capture | Speech skipped or playback fails; vibration continues |
| Python process stopped/killed | MCU distance/vibration continues |
| Camera unplugged | Capture fails with timeout; retries; vibration continues |
| Distance sensor unplugged | Fault indication where I2C permits; do not interpret silence as safety |
| Cold power cycle | Verify MCU sketch persists, then Linux/audio/service reconnect |

Photos are held in RAM and sent over HTTPS. `store: false` disables stored
Responses; it does not promise zero provider retention. Generated speech is a
temporary local WAV deleted after playback. No images or descriptions are logged
by this program. Normal filesystem and process-memory limitations still apply.

## Validation status

The Python code has offline unit tests covering Bluetooth-only routing, no upload
without earphones, stale-result suppression, cloud failure isolation, and
disconnection before playback. Run `python3 -m unittest discover -s tests -v`.
No live API request, UNO Q compile/upload, camera capture, or Bluetooth playback
has been tested in this workspace. Hardware acceptance checks above are required.

## Primary references

- https://docs.arduino.cc/tutorials/uno-q/user-manual/
- https://github.com/arduino-libraries/Arduino_Modulino/blob/main/src/Modulino.h
- https://developers.openai.com/api/reference/python
- https://developers.openai.com/api/docs/models/gpt-4.1-mini

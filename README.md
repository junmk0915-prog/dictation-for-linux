# vtt-app

**Dictation for Linux users: A local-first dictation workflow for Ubuntu on Wayland.**

`vtt-app` is a local-first transcription service designed for the realities of the Ubuntu desktop stack: **ALSA for capture, Wayland for session security, systemd for service management, and whisper.cpp for on-device inference**.

Built first for **personal use** and published openly for **education and research**, this project is aimed at Linux users who still lack a good, Linux-native dictation workflow.

## The Context

This project is built specifically for **Ubuntu** and **Wayland**, not as a generic cross-platform desktop app. The design assumes that speech capture, transcription, and transcript delivery should integrate with native Linux subsystems instead of bypassing them.

For many Linux users, there is still **no clean, dependable dictation tool that feels native to the desktop**. `vtt-app` exists to close that gap with a workflow that respects the Linux session model instead of fighting it.

| Linux subsystem | How `vtt-app` uses it | Why it matters |
| --- | --- | --- |
| **ALSA / `arecord`** | Captures microphone input directly from the system audio stack. | Keeps recording simple, transparent, and scriptable on Ubuntu. |
| **Wayland clipboard and input helpers** | Copies the final transcript and optionally attempts delivery into the active window. | Respects the stricter security model of Wayland while still enabling practical desktop workflows. |
| **systemd user services** | Keeps the backend daemon available across a desktop session. | Makes the app feel like part of the OS rather than a one-off terminal command. |
| **Unix domain sockets** | Exposes local control between the CLI, service, and extension components. | Keeps the control path local, fast, and Linux-native. |
| **whisper.cpp + ggml models** | Runs speech recognition locally with the `whisper-cli` binary and a downloaded `ggml` model. | Avoids requiring a cloud transcription service for the core path. |

The result is a tool that fits naturally into a GNOME-on-Wayland workflow: record, stop, transcribe locally, and optionally have the text delivered where you are already working.

## Main Product Features

- **Local-first speech recognition** powered by `whisper.cpp` and downloaded `ggml` Whisper models.
- **Ubuntu-ready audio capture** using `arecord` and a configurable recording device.
- **Foreground daemon plus CLI control** through `vttctl serve`, `start`, `stop`, `status`, and `transcribe` commands.
- **Optional transcript polishing** via DashScope using an OpenAI-compatible API endpoint (you can change it to your own provider).
- **Wayland-oriented delivery flow** using clipboard-first behavior with optional paste helpers.
- **GNOME Shell extension integration** for top-bar controls, shortcut handling, and stop-to-deliver behavior.
- **Session-friendly deployment** through helper scripts for `systemd --user` and GNOME Shell.

## User Experience (UX)

**Click start or hit the shortcut to begin recording, stop once, and the transcript appears in the focused text field when the desktop permits delivery.**

## Installation & Getting Started

### 1. Install system dependencies

Use Ubuntu packages for the core runtime and Wayland helpers:

```bash
sudo apt update
sudo apt install -y python3-venv wl-clipboard wtype ydotool ydotoold
```

If you want reliable `ydotool` support on Ubuntu, install the included compatibility unit:

```bash
sudo ./scripts/install_ydotoold_service.sh
```

### 2. Build or provide `whisper.cpp`

This repository expects a built checkout at [whisper.cpp](whisper.cpp). After cloning or updating the upstream project, build it and make sure `whisper-cli` is available under `whisper.cpp/build/bin/`.

### 3. Download a Whisper model

Download a multilingual `ggml` model if one is not already present:

```bash
cd whisper.cpp
./models/download-ggml-model.sh base
cd ..
```

### 4. Bootstrap the Python environment

Create or refresh the virtual environment and install the package:

```bash
./scripts/bootstrap_aliyun_venv.sh
```

### 5. Create local configuration

Copy the example files and keep the real local files untracked:

```bash
cp .env.local.example .env.local
cp config/default.example.json config/local.json
```

Use `.env.local` for secrets and local path overrides:

```bash
DASHSCOPE_API_KEY="your-dashscope-api-key-here"
DASHSCOPE_BASE_URL="https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
DASHSCOPE_MODEL="qwen-plus"
DASHSCOPE_SYSTEM_PROMPT="You clean up speech-to-text output. Preserve meaning, language, names, and wording. Only fix punctuation, spacing, casing, and obvious recognition artifacts. Do not add facts."
VTT_AUTO_DELIVER="false"
VTT_APP_CONFIG="/absolute/path/to/config/local.json"
VTT_WHISPER_BINARY="/absolute/path/to/whisper.cpp/build/bin/whisper-cli"
VTT_WHISPER_MODEL="/absolute/path/to/whisper.cpp/models/ggml-base.bin"
```

Notes:

- **`.env.local` is ignored by git**. The example file lives at [/.env.local.example](.env.local.example).
- **`config/default.example.json`** holds non-secret defaults, while `.env.local` can override service endpoints and local binary/model paths.
- If needed, point the app at an alternate env file with `VTT_APP_ENV_FILE`.

### 6. Optional: install the user service and GNOME extension

Install the user service so the backend starts like a desktop component:

```bash
./scripts/install_user_service.sh
```

The tracked unit is a template. The setup script renders it with `VTT_APP_ROOT`, `VTTCTL_BIN`, and `VTT_APP_ENV_FILE` for your local machine.

To install the GNOME Shell extension scaffold:

```bash
./scripts/install_gnome_extension.sh
```

The setup script also writes your local backend command and env-file paths into GNOME settings so the tracked schema can stay generic.

### Release note

This repository is shared for **personal-use experimentation, education, and research**. It is not presented as a polished commercial dictation product, and Wayland delivery behavior remains subject to compositor and desktop security constraints.

## Usage Instructions

### How to start the application

Run the backend in the foreground:

```bash
.venv/bin/vttctl serve
```

If you installed the user service, start it through `systemd --user` instead:

```bash
systemctl --user start vtt-app.service
```

To verify the backend is ready:

```bash
.venv/bin/vttctl status
```

### How to start recording

Once the backend is running, begin a capture session with:

```bash
.venv/bin/vttctl start
```

You can also override the recording limit for a single session:

```bash
.venv/bin/vttctl start --max-seconds 30
```

### How to end recording

Stop the current recording and process the audio:

```bash
.venv/bin/vttctl stop
```

If you want the final transcript copied and optionally delivered into the active window:

```bash
.venv/bin/vttctl stop --deliver
```

If DashScope polish is enabled in your local config, you can explicitly control that behavior per request:

```bash
.venv/bin/vttctl stop --polish
.venv/bin/vttctl stop --no-polish
```

To transcribe an existing file instead of a live recording:

```bash
.venv/bin/vttctl transcribe /path/to/audio.wav
```

### How to quit the application

If you started the backend in the foreground, stop it with **`Ctrl+C`** in that terminal.

If you are running the user service, stop it with:

```bash
systemctl --user stop vtt-app.service
```

To disable the service from starting automatically in future sessions:

```bash
systemctl --user disable vtt-app.service
```

## Operational Notes

- On Wayland, transcript delivery uses `wl-copy` from `wl-clipboard` first and then tries paste helpers.
- If `paste_command` is left empty, the app tries `wtype`, then `ydotool`, then `xdotool` on X11.
- On GNOME Wayland, `wtype` often fails with `Compositor does not support the virtual keyboard protocol`. In that case, clipboard delivery still works and `ydotool` is the more practical fallback.
- The GNOME Shell extension also tries a shell-side `Ctrl+V` after copying the transcript, but fully reliable automatic paste still depends on compositor and application behavior.
- The hardware **`Fn`** key is generally not exposed as a normal GNOME keybinding, so the extension uses a standard GNOME accelerator instead.

## GNOME Extension

There is now a GNOME Shell extension scaffold in [gnome-extension](gnome-extension).

Current extension capabilities:

- **Top-bar indicator** labeled `VTT`
- **Toggle shortcut** to start and stop recording
- **Panel label toggle** for showing or hiding the `VTT` text label
- **Status polling** against the local backend
- **Optional transcript delivery** after stop

The default shortcut is **`<Super><Alt>v`**. 

Open extension preferences with:

```bash
gnome-extensions prefs vtt-wayland@local
```

If GNOME reports that the extension does not have preferences even though [gnome-extension/vtt-wayland@local/prefs.js](gnome-extension/vtt-wayland@local/prefs.js) exists, log out and back in so the shell refreshes the extension metadata.

## Acknowledgements & Open Source Attribution

This project is built on top of several excellent open source tools and frameworks. We gratefully acknowledge the maintainers and contributors whose work makes this project possible.

### Speech Inference & Models

| Project | Role in this project | Official link | License |
| --- | --- | --- | --- |
| whisper.cpp | Local speech-to-text inference engine used to run Whisper models on-device. | https://github.com/ggml-org/whisper.cpp | MIT |
| ggml | Low-level tensor and inference library used by whisper.cpp. | https://github.com/ggml-org/ggml | MIT |
| OpenAI Whisper | Upstream Whisper model family and research implementation that informs the transcription pipeline used here. | https://github.com/openai/whisper | MIT |
| ggml-base model distribution | Converted `ggml-base` model artifact downloaded from the Hugging Face `ggerganov/whisper.cpp` repository for local inference. | https://huggingface.co/ggerganov/whisper.cpp | MIT |

### Application Runtime & Packaging

| Project | Role in this project | Official link | License |
| --- | --- | --- | --- |
| Python | Primary backend runtime for the CLI, daemon, configuration loading, IPC, and orchestration logic. | https://www.python.org/ | PSF License |
| setuptools | Python packaging and build backend used to package and expose the `vttctl` entry point. | https://setuptools.pypa.io/ | MIT |

### Desktop UI & GNOME Integration

| Project | Role in this project | Official link | License |
| --- | --- | --- | --- |
| GTK | Widget toolkit used by the GNOME extension preferences UI. | https://www.gtk.org/ | LGPL-2.1-or-later |
| libadwaita | GNOME application UI components used in the extension preferences window. | https://gnome.pages.gitlab.gnome.org/libadwaita/ | LGPL-2.1-or-later |
| GNOME Shell Extensions / GJS | JavaScript-based extension platform used for the panel indicator, shortcut handling, and GNOME Shell integration. | https://gjs.guide/extensions/ | LGPL-2.0-or-later / MIT |

### System Utilities & Platform Services

| Project | Role in this project | Official link | License |
| --- | --- | --- | --- |
| systemd | User service management for keeping the local backend daemon available after login. | https://systemd.io/ | LGPL-2.1-or-later |
| ALSA / arecord | Linux audio capture used by the recording workflow. | https://www.alsa-project.org/ | GPL-2.0-or-later (Utilities) / LGPL-2.1-or-later (Library) |
| wl-clipboard, wtype, ydotool | Optional Linux desktop delivery helpers used for clipboard and paste automation on Wayland. | https://github.com/bugaevc/wl-clipboard, https://github.com/atx/wtype, https://github.com/ReimuNotMoe/ydotool | wl-clipboard:GPL-3.0-or-later, wtype:MIT,ydotool:AGPL-3.0-only |

All product names, trademarks, service marks, and registered trademarks referenced in this project are the property of their respective owners. All copyrights in third-party software, frameworks, and model assets remain with their respective authors and licensors.

The MIT License in this repository applies to the original `vtt-app` source code. Third-party software invoked by this project remains under its own license, and the attribution summary in this README is provided for transparency rather than as a separate bundled notice requirement.
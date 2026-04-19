# GNOME Shell Extension

This folder contains the first GNOME Shell extension scaffold for the voice-to-text app.

Current behavior:

- Adds a top-bar indicator labeled `VTT`
- Shows idle, recording, working, and error states
- Provides a menu action to start and stop recording
- Includes a `Panel` toggle to show or hide the `VTT` text label beside the icon
- Registers a global shortcut that toggles recording on and off
- Calls the existing Python backend through `vttctl`
- Requests transcript delivery on stop by default, and now tries to paste from inside GNOME Shell rather than relying only on `wtype`
- Waits briefly for the clipboard to settle, then prefers external paste helpers on Wayland before falling back to a shell-side Ctrl+V attempt

Current limitation:

- The shortcut is toggle-to-record, not hold-to-record yet
- GNOME's stable keybinding API gives a clean shortcut press event, but not the hold-and-release behavior needed for exact push-to-talk semantics
- Exact `Fn` binding is not available through normal GNOME keybindings, because `Fn` is usually not exposed to user space as a standard accelerator
- Focused-field insertion now first tries a GNOME Shell-side clipboard-and-paste path, then falls back to `ydotool` if it is installed, but it may still fail depending on the focused app and shell permissions

On Ubuntu, the `ydotoold` package may be installed without a systemd unit. Use [scripts/install_ydotoold_service.sh](../scripts/install_ydotoold_service.sh) from the repo root with `sudo` to install a compatible unit.

## Install

Run:

```bash
./scripts/install_user_service.sh
./scripts/install_gnome_extension.sh
```

The user service keeps the Python backend daemon running so the extension can talk to it after login.

The install scripts render local paths into user-managed settings at install time so the tracked unit and schema can stay free of workstation-specific paths.

That copies the extension into your local GNOME Shell extensions directory and compiles its schema.

If `gnome-extensions` is installed, the script also attempts to enable it:

```bash
gnome-extensions enable vtt-wayland@local
```

You can inspect the backend service with:

```bash
systemctl --user status vtt-app.service
```

You can open the extension preferences with:

```bash
gnome-extensions prefs vtt-wayland@local
```

If GNOME still says the extension does not have preferences, log out and back in. GNOME Shell may continue to report `hasPrefs: false` until the session metadata is refreshed.

## Defaults

The tracked schema defaults are public-safe placeholders:

- backend command: `VTTCTL_BIN`
- env file: `VTT_APP_ENV_FILE`
- shortcut: `<Super><Alt>v`

The install script seeds your local GNOME settings with concrete paths, so normal local installs still work without committing workstation-specific values.

This is not `Fn`, because `Fn` is generally not bindable in GNOME Shell extensions using normal keybinding APIs. The older `<Super><Shift>space` choice conflicts with GNOME's input-source switching shortcut.

These can be changed later through `gsettings` or a future preferences UI.
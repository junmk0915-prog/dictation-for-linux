import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const STATUS = {
    IDLE: 'idle',
    RECORDING: 'recording',
    WORKING: 'working',
    ERROR: 'error',
};

const STATUS_TEXT = {
    [STATUS.IDLE]: 'Idle',
    [STATUS.RECORDING]: 'Recording',
    [STATUS.WORKING]: 'Working',
    [STATUS.ERROR]: 'Error',
};

const STATUS_ICON = {
    [STATUS.IDLE]: 'audio-input-microphone-symbolic',
    [STATUS.RECORDING]: 'media-record-symbolic',
    [STATUS.WORKING]: 'content-loading-symbolic',
    [STATUS.ERROR]: 'dialog-warning-symbolic',
};

const LEGACY_TOGGLE_SHORTCUT = '<Super><Shift>space';
const DEFAULT_TOGGLE_SHORTCUT = '<Super><Alt>v';
const DEFAULT_BACKEND_COMMAND_ENV = 'VTTCTL_BIN';
const DEFAULT_ENV_FILE_ENV = 'VTT_APP_ENV_FILE';
const ENV_VAR_NAME = /^[A-Z][A-Z0-9_]*$/;

const VttIndicator = GObject.registerClass(
class VttIndicator extends PanelMenu.Button {
    _init(controller) {
        super._init(0.0, 'VTT Indicator');

        this._controller = controller;
        this._box = new St.BoxLayout({style_class: 'panel-status-menu-box'});
        this._icon = new St.Icon({
            icon_name: STATUS_ICON[STATUS.IDLE],
            style_class: 'system-status-icon',
        });
        this._label = new St.Label({
            text: 'VTT',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._box.add_child(this._icon);
        this._box.add_child(this._label);
        this.add_child(this._box);

        this._statusItem = new PopupMenu.PopupMenuItem('Status: Idle', {
            reactive: false,
            can_focus: false,
        });
        this.menu.addMenuItem(this._statusItem);

        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        this._toggleItem = new PopupMenu.PopupMenuItem('Start Recording');
        this._toggleItem.connect('activate', () => {
            void this._controller.toggleRecording();
        });
        this.menu.addMenuItem(this._toggleItem);

        this._panelItem = new PopupMenu.PopupSwitchMenuItem('Panel', controller.panelLabelVisible);
        this._panelItem.connect('toggled', (_item, state) => {
            controller.setPanelLabelVisible(state);
        });
        this.menu.addMenuItem(this._panelItem);

        this._polishItem = new PopupMenu.PopupSwitchMenuItem('Allow Cloud LLM', controller.polishOnStop);
        this._polishItem.connect('toggled', (_item, state) => {
            controller.setPolishOnStop(state);
        });
        this.menu.addMenuItem(this._polishItem);

        this._deliverItem = new PopupMenu.PopupSwitchMenuItem('Deliver On Stop', controller.deliverOnStop);
        this._deliverItem.connect('toggled', (_item, state) => {
            controller.setDeliverOnStop(state);
        });
        this.menu.addMenuItem(this._deliverItem);

        this._refreshItem = new PopupMenu.PopupMenuItem('Refresh Status');
        this._refreshItem.connect('activate', () => {
            void this._controller.refreshStatus(true);
        });
        this.menu.addMenuItem(this._refreshItem);

        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        this._preferencesItem = new PopupMenu.PopupMenuItem('Preferences');
        this._preferencesItem.connect('activate', () => {
            this._controller.openPreferences();
        });
        this.menu.addMenuItem(this._preferencesItem);
    }

    setState(state, detail = '') {
        this._icon.icon_name = STATUS_ICON[state] ?? STATUS_ICON[STATUS.ERROR];
        this._statusItem.label.text = `Status: ${STATUS_TEXT[state] ?? 'Unknown'}${detail ? ` - ${detail}` : ''}`;
        this._toggleItem.label.text = state === STATUS.RECORDING ? 'Stop Recording' : 'Start Recording';
    }

    setDeliverOnStop(state) {
        this._deliverItem.setToggleState(state);
    }

    setPolishOnStop(state) {
        this._polishItem.setToggleState(state);
    }

    setPanelLabelVisible(state) {
        this._label.visible = state;
        this._panelItem.setToggleState(state);
    }
});

export default class VttWaylandExtension extends Extension {
    enable() {
        this._settings = this.getSettings();
        this._migrateShortcutSetting();
        this._indicator = new VttIndicator(this);
        this._clipboard = St.Clipboard.get_default();
        this._status = STATUS.IDLE;
        this._recording = false;
        this._busy = false;
        this._pollId = null;
        this._shortcutBound = false;
        this._settingsSignals = [];

        Main.panel.addToStatusArea(this.uuid, this._indicator);
        this._settingsSignals.push(
            this._settings.connect('changed::toggle-shortcut', () => {
                this._rebindShortcut();
            })
        );
        this._settingsSignals.push(
            this._settings.connect('changed::polish-on-stop', () => {
                this._indicator?.setPolishOnStop(this.polishOnStop);
            })
        );
        this._settingsSignals.push(
            this._settings.connect('changed::deliver-on-stop', () => {
                this._indicator?.setDeliverOnStop(this.deliverOnStop);
            })
        );
        this._settingsSignals.push(
            this._settings.connect('changed::show-panel-label', () => {
                this._indicator?.setPanelLabelVisible(this.panelLabelVisible);
            })
        );
        this._indicator.setPanelLabelVisible(this.panelLabelVisible);
        this._rebindShortcut();
        this._startPolling();
        void this.refreshStatus(false);
    }

    disable() {
        if (this._pollId) {
            GLib.source_remove(this._pollId);
            this._pollId = null;
        }

        if (this._shortcutBound)
            Main.wm.removeKeybinding('toggle-shortcut');
        this._shortcutBound = false;

        for (const signalId of this._settingsSignals ?? [])
            this._settings?.disconnect(signalId);
        this._settingsSignals = [];

        this._indicator?.destroy();
        this._indicator = null;
        this._settings = null;
    }

    get deliverOnStop() {
        return this._settings.get_boolean('deliver-on-stop');
    }

    get polishOnStop() {
        return this._settings.get_boolean('polish-on-stop');
    }

    get panelLabelVisible() {
        return this._settings.get_boolean('show-panel-label');
    }

    setDeliverOnStop(state) {
        this._settings.set_boolean('deliver-on-stop', state);
        this._indicator?.setDeliverOnStop(state);
    }

    setPolishOnStop(state) {
        this._settings.set_boolean('polish-on-stop', state);
        this._indicator?.setPolishOnStop(state);
    }

    setPanelLabelVisible(state) {
        this._settings.set_boolean('show-panel-label', state);
        this._indicator?.setPanelLabelVisible(state);
    }

    _backendCommand() {
        return this._resolveConfiguredValue(
            this._settings.get_string('backend-command'),
            DEFAULT_BACKEND_COMMAND_ENV,
            'vttctl'
        );
    }

    _envFile() {
        return this._resolveConfiguredValue(
            this._settings.get_string('env-file'),
            DEFAULT_ENV_FILE_ENV,
            ''
        );
    }

    _resolveConfiguredValue(configuredValue, fallbackEnvName, fallbackValue) {
        const trimmed = configuredValue.trim();
        if (!trimmed)
            return GLib.getenv(fallbackEnvName) ?? fallbackValue;

        if (ENV_VAR_NAME.test(trimmed))
            return GLib.getenv(trimmed) ?? fallbackValue;

        return trimmed;
    }

    _setState(state, detail = '') {
        this._status = state;
        this._indicator?.setState(state, detail);
    }

    _notify(title, body) {
        Main.notify(title, body);
    }

    _copyToClipboard(text) {
        this._clipboard.set_text(St.ClipboardType.CLIPBOARD, text);
    }

    _commandExists(command) {
        return GLib.find_program_in_path(command) !== null;
    }

    _ydotoolSocketPath() {
        const socketPath = '/tmp/.ydotool_socket';
        const file = Gio.File.new_for_path(socketPath);
        return file.query_exists(null) ? socketPath : null;
    }

    async _runUtility(argv) {
        const launcher = new Gio.SubprocessLauncher({
            flags: Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE,
        });

        if (argv[0] === 'ydotool') {
            const socketPath = this._ydotoolSocketPath();
            if (socketPath)
                launcher.setenv('YDOTOOL_SOCKET', socketPath, true);
        }

        const proc = launcher.spawnv(argv);
        return await new Promise((resolve, reject) => {
            proc.communicate_utf8_async(null, null, (subprocess, result) => {
                try {
                    const [, stdout, stderr] = subprocess.communicate_utf8_finish(result);
                    if (!subprocess.get_successful()) {
                        reject(new Error(stderr?.trim() || stdout?.trim() || `${argv[0]} failed`));
                        return;
                    }

                    resolve(stdout?.trim() ?? '');
                } catch (error) {
                    reject(error);
                }
            });
        });
    }

    _isWayland() {
        return GLib.getenv('XDG_SESSION_TYPE') === 'wayland' || GLib.getenv('WAYLAND_DISPLAY') !== null;
    }

    _pasteHelperCommands() {
        const commands = [];

        if (this._commandExists('ydotool'))
            commands.push(['ydotool', 'key', '29:1', '47:1', '47:0', '29:0']);

        if (!this._isWayland() && this._commandExists('xdotool'))
            commands.push(['xdotool', 'key', 'ctrl+v']);

        return commands;
    }

    _wait(milliseconds) {
        return new Promise(resolve => {
            GLib.timeout_add(GLib.PRIORITY_DEFAULT, milliseconds, () => {
                resolve();
                return GLib.SOURCE_REMOVE;
            });
        });
    }

    _pasteFromClipboard() {
        const seat = Clutter.get_default_backend().get_default_seat();
        const keyboard = seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        const now = GLib.get_monotonic_time();

        keyboard.notify_keyval(now, Clutter.KEY_Control_L, Clutter.KeyState.PRESSED);
        keyboard.notify_keyval(now + 1, Clutter.KEY_v, Clutter.KeyState.PRESSED);
        keyboard.notify_keyval(now + 2, Clutter.KEY_v, Clutter.KeyState.RELEASED);
        keyboard.notify_keyval(now + 3, Clutter.KEY_Control_L, Clutter.KeyState.RELEASED);
    }

    _migrateShortcutSetting() {
        const current = this._settings.get_strv('toggle-shortcut');
        if (current.length === 1 && current[0] === LEGACY_TOGGLE_SHORTCUT) {
            this._settings.set_strv('toggle-shortcut', [DEFAULT_TOGGLE_SHORTCUT]);
            this._notify(
                'VTT shortcut updated',
                `${LEGACY_TOGGLE_SHORTCUT} conflicts with GNOME input-source switching, so the extension now uses ${DEFAULT_TOGGLE_SHORTCUT}.`
            );
        }
    }

    async _deliverTranscript(transcript) {
        const pasteHelpers = this._pasteHelperCommands();

        try {
            this._copyToClipboard(transcript);
            await this._wait(120);

            if (this._isWayland()) {
                for (const command of pasteHelpers) {
                    try {
                        await this._runUtility(command);
                        return {
                            delivered: true,
                            message: `Transcript pasted via ${command[0]}`,
                        };
                    } catch (helperError) {
                        // Fall through to the shell-side Ctrl+V attempt below.
                    }
                }
            }

            this._pasteFromClipboard();
            return {
                delivered: true,
                message: 'Transcript pasted into the active field',
            };
        } catch (error) {
            let lastMessage = `Transcript copied to clipboard but shell paste failed: ${error.message}`;

            for (const command of pasteHelpers) {
                try {
                    await this._runUtility(command);
                    return {
                        delivered: true,
                        message: `Transcript pasted via ${command[0]}`,
                    };
                } catch (helperError) {
                    lastMessage = `Transcript copied to clipboard but ${command[0]} failed: ${helperError.message}`;
                }
            }

            return {
                delivered: false,
                message: `${lastMessage}. Install and configure ydotool for reliable automatic paste on GNOME Wayland, or paste manually with Ctrl+V.`,
            };
        }
    }

    _rebindShortcut() {
        if (this._shortcutBound) {
            Main.wm.removeKeybinding('toggle-shortcut');
            this._shortcutBound = false;
        }

        Main.wm.addKeybinding(
            'toggle-shortcut',
            this._settings,
            Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
            Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW,
            () => {
                void this.toggleRecording();
            }
        );
        this._shortcutBound = true;
    }

    _startPolling() {
        const interval = Math.max(1, this._settings.get_int('status-poll-seconds'));
        this._pollId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, interval, () => {
            void this.refreshStatus(false);
            return GLib.SOURCE_CONTINUE;
        });
    }

    async _runBackend(args) {
        const launcher = new Gio.SubprocessLauncher({
            flags: Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE,
        });

        const envFile = this._envFile();
        if (envFile)
            launcher.setenv('VTT_APP_ENV_FILE', envFile, true);

        const proc = launcher.spawnv([this._backendCommand(), ...args]);

        return await new Promise((resolve, reject) => {
            proc.communicate_utf8_async(null, null, (subprocess, result) => {
                try {
                    const [, stdout, stderr] = subprocess.communicate_utf8_finish(result);
                    if (!subprocess.get_successful()) {
                        reject(new Error(stderr?.trim() || stdout?.trim() || 'backend command failed'));
                        return;
                    }

                    resolve(stdout?.trim() ?? '');
                } catch (error) {
                    reject(error);
                }
            });
        });
    }

    async _runBackendJson(args) {
        const stdout = await this._runBackend(args);
        if (!stdout)
            return {};
        return JSON.parse(stdout);
    }

    async toggleRecording() {
        if (this._busy)
            return;

        if (this._recording)
            await this.stopRecording();
        else
            await this.startRecording();
    }

    async startRecording() {
        this._busy = true;
        this._setState(STATUS.WORKING, 'Starting');

        try {
            await this._runBackendJson(['start']);
            this._recording = true;
            this._setState(STATUS.RECORDING);
        } catch (error) {
            this._recording = false;
            this._setState(STATUS.ERROR, 'Start failed');
            this._notify('VTT start failed', `${error.message}`);
        } finally {
            this._busy = false;
        }
    }

    async stopRecording() {
        this._busy = true;
        this._setState(STATUS.WORKING, 'Transcribing');

        const args = ['stop', '--no-deliver'];
        if (!this.polishOnStop)
            args.push('--no-polish');

        try {
            const result = await this._runBackendJson(args);
            this._recording = false;
            this._setState(STATUS.IDLE);

            const transcript = result.transcript_final || result.transcript_raw || '';
            if (transcript)
                this._notify('VTT transcript ready', transcript);

            if (this.deliverOnStop && transcript) {
                const delivery = await this._deliverTranscript(transcript);
                if (!delivery.delivered)
                    this._notify('VTT delivery note', delivery.message);
            }
        } catch (error) {
            this._recording = false;
            this._setState(STATUS.ERROR, 'Stop failed');
            this._notify('VTT stop failed', `${error.message}`);
        } finally {
            this._busy = false;
            void this.refreshStatus(false);
        }
    }

    async refreshStatus(notifyOnFailure) {
        if (this._busy)
            return;

        try {
            const result = await this._runBackendJson(['status']);
            this._recording = Boolean(result.recording);

            if (this._recording) {
                this._setState(STATUS.RECORDING);
                return;
            }

            const lastError = result.last_result?.error;
            if (lastError) {
                this._setState(STATUS.ERROR, 'Last run failed');
                return;
            }

            this._setState(STATUS.IDLE);
        } catch (error) {
            this._recording = false;
            this._setState(STATUS.ERROR, 'Backend unavailable');
            if (notifyOnFailure)
                this._notify('VTT backend unavailable', `${error.message}`);
        }
    }
}
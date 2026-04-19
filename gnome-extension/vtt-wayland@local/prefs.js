import Adw from 'gi://Adw';
import Gtk from 'gi://Gtk';

import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

const DEFAULT_TOGGLE_SHORTCUT = '<Super><Alt>v';
const DEFAULT_BACKEND_COMMAND = 'VTTCTL_BIN';
const DEFAULT_ENV_FILE = 'VTT_APP_ENV_FILE';

function singleShortcut(settings) {
    const current = settings.get_strv('toggle-shortcut');
    return current.length > 0 ? current[0] : '';
}

export default class VttWaylandPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const settings = this.getSettings();

        window.set_default_size(720, 480);

        const page = new Adw.PreferencesPage();

        const behavior = new Adw.PreferencesGroup({
            title: 'Behavior',
            description: 'Configure the GNOME Shell bridge for the local voice-to-text backend.',
        });

        const shortcutRow = new Adw.ActionRow({
            title: 'Toggle shortcut',
            subtitle: 'Use a GNOME accelerator string such as &lt;Super&gt;&lt;Alt&gt;v. Fn is generally not bindable in GNOME Shell.',
        });
        const shortcutEntry = new Gtk.Entry({
            hexpand: true,
            text: singleShortcut(settings),
        });
        shortcutEntry.connect('activate', entry => {
            const text = entry.get_text().trim();
            settings.set_strv('toggle-shortcut', text ? [text] : []);
        });
        shortcutRow.add_suffix(shortcutEntry);
        shortcutRow.activatable_widget = shortcutEntry;
        behavior.add(shortcutRow);

        const panelRow = new Adw.SwitchRow({
            title: 'Panel',
            subtitle: 'Show the VTT text label in the top bar next to the microphone icon.',
            active: settings.get_boolean('show-panel-label'),
        });
        panelRow.connect('notify::active', row => {
            settings.set_boolean('show-panel-label', row.active);
        });
        behavior.add(panelRow);

        const polishRow = new Adw.SwitchRow({
            title: 'Allow Cloud LLM polish',
            subtitle: 'If off, transcripts stay local and are never sent to DashScope. If on, the backend follows its DashScope configuration.',
            active: settings.get_boolean('polish-on-stop'),
        });
        polishRow.connect('notify::active', row => {
            settings.set_boolean('polish-on-stop', row.active);
        });
        behavior.add(polishRow);

        const deliverRow = new Adw.SwitchRow({
            title: 'Deliver on stop',
            subtitle: 'Try to paste the transcript into the currently focused field after transcription finishes.',
            active: settings.get_boolean('deliver-on-stop'),
        });
        deliverRow.connect('notify::active', row => {
            settings.set_boolean('deliver-on-stop', row.active);
        });
        behavior.add(deliverRow);

        const noteRow = new Adw.ActionRow({
            title: 'Shortcut note',
            subtitle: `GNOME commonly uses &lt;Super&gt;&lt;Shift&gt;space for input-source switching, so the extension default is ${DEFAULT_TOGGLE_SHORTCUT}. The hardware Fn key is usually not exposed as a standard GNOME keybinding.`,
        });
        behavior.add(noteRow);

        const backend = new Adw.PreferencesGroup({
            title: 'Backend Paths',
            description: 'These values tell the extension which backend binary and env file to launch. They can be absolute paths or environment variable names.',
        });

        const backendRow = new Adw.ActionRow({
            title: 'Backend command',
            subtitle: `Use an absolute path or an environment variable name such as ${DEFAULT_BACKEND_COMMAND}.`,
        });
        const backendEntry = new Gtk.Entry({
            hexpand: true,
            text: settings.get_string('backend-command'),
        });
        backendEntry.connect('activate', entry => {
            settings.set_string('backend-command', entry.get_text().trim());
        });
        backendRow.add_suffix(backendEntry);
        backendRow.activatable_widget = backendEntry;
        backend.add(backendRow);

        const envRow = new Adw.ActionRow({
            title: 'Env file',
            subtitle: `Use an absolute path or an environment variable name such as ${DEFAULT_ENV_FILE}.`,
        });
        const envEntry = new Gtk.Entry({
            hexpand: true,
            text: settings.get_string('env-file'),
        });
        envEntry.connect('activate', entry => {
            settings.set_string('env-file', entry.get_text().trim());
        });
        envRow.add_suffix(envEntry);
        envRow.activatable_widget = envEntry;
        backend.add(envRow);

        page.add(behavior);
        page.add(backend);
        window.add(page);
    }
}
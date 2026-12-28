// The fine mode (ADR-0016): two coarse observations, given only while the
// daemon's key file is there, which means I turned the mode on. Kept apart
// from extension.js so that what it may ever tell fits in one screen.

import GLib from 'gi://GLib';

// The daemon's fingerprint key, or null when the fine mode is off.
export function readKey() {
    try {
        const path = GLib.build_filenamev(
            [GLib.get_user_runtime_dir(), 'fidusachates', 'fine-key']);
        const [ok, bytes] = GLib.file_get_contents(path);
        const hex = ok ? new TextDecoder().decode(bytes).trim() : '';
        if (!/^[0-9a-f]{64}$/.test(hex))
            return null;
        return Uint8Array.from(hex.match(/../g), h => parseInt(h, 16));
    } catch {
        return null;
    }
}

// Which ninth of its monitor a point is in: 0 top left, 8 bottom right, -1 on
// no monitor. The point itself goes no further.
export function zoneOf(x, y, monitors) {
    for (const m of monitors) {
        const col = Math.floor(3 * (x - m.x) / m.width);
        const row = Math.floor(3 * (y - m.y) / m.height);
        if (col >= 0 && col < 3 && row >= 0 && row < 3)
            return 3 * row + col;
    }
    return -1;
}

// A keyed fingerprint of an application: the same one every day here,
// meaningless on another machine or without the key.
export function fingerprint(key, id) {
    if (!id)
        return '';
    return GLib.compute_hmac_for_string(GLib.ChecksumType.SHA256, key, id, -1).slice(0, 16);
}

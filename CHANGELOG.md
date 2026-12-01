# Changelog

All notable changes to this project are documented here. The section whose
heading matches a release tag (e.g. `## v2.1.1`) is used as that release's notes,
with GitHub's auto-generated commit list appended below it.

## v2.1.7

### Fixed
- Login push prompts now appear: pushes whose encryption headers carry extra
  parameters no longer fail with "Invalid EC key" (#14).
- QR sign-in no longer stops with "CloudSession expired" after a few days. The
  login now ticks Riot's "Stay signed in", and the refreshed sign-in Riot sends
  back is saved. Accounts added before this version may need to be removed and
  added again once.

### Added
- A warning after adding an account if Riot still gave a short sign-in.

## v2.1.6

### Fixed
- Opening the app while it's already running in the tray now brings up the
  running window instead of starting a second copy with its own tray icon.

## v2.1.5

### Fixed
- Fresh push registration now sends the Android app identity required by the
  restricted Firebase key, so new devices can receive login approvals.

## v2.1.4

### Added
- Installable Windows build with Start Menu and optional desktop shortcuts.
- Faster-starting folder distribution alongside the portable executable.

### Improved
- Renamed "Add via Login" to "Add an account" and removed manual account entry.
- Load QR scanner libraries only when scanning starts.
- Prefer the installer for in-app updates.

## v2.1.3

### Fixed
- Fixed a crash on startup in v2.1.2 ("No module named 'logging.handlers'") that
  prevented the app from opening. If you're on v2.1.2, download this build
  manually from the releases page — the broken build cannot auto-update itself.

## v2.1.2

### Fixed
- Push notifications now arrive reliably. A bug in the FCM library made it crash
  while decrypting an incoming push ("Incorrect padding" / "Invalid EC key") and
  shut the whole listener down, so no login approvals were delivered. Decryption
  is now padded correctly, and a single undecryptable message is skipped instead
  of killing the listener.

### Added
- The "update available" prompt now shows the new version's release notes.

## v2.1.1

### Fixed
- Login-approval prompts no longer pile up on every launch. The FCM listener now
  persists which pushes it has seen and acknowledges them, so the server stops
  replaying its backlog of old login attempts.
- Auto-update no longer crashes with "Failed to load python312.dll" on restart.
  The updater clears the PyInstaller onefile hand-off variables before relaunch,
  downloads on a background thread with a progress bar, verifies the download,
  and runs the swap silently (no console windows).

### Added
- Detailed error dialog: a clear message plus an expandable, copy-pasteable pane
  showing the full server response (status, headers, body) for easy bug reports,
  with a Discord contact for help.
- Share & import accounts with a single code. Sharing carries the 2FA seed and
  sign-in session; on import the push device is re-registered so login approvals
  arrive on the importing machine.

## v2.1.0

### Changed
- Add-via-Login now uses a bundled stealth Chromium (Patchright) instead of the
  Qt WebEngine browser, which the login captcha was blocking.

"""Runtime fixes for firebase-messaging 0.4.5 that break push delivery.

Two problems, both patched here because 0.4.5 is the latest release:

1. `_decrypt_raw_data` base64url-decodes the push `crypto-key` and `salt`
   WITHOUT re-adding padding. Those values are unpadded base64url (an EC public
   key is 65 bytes -> 87 chars, never a multiple of 4), so every encrypted push
   raised `binascii.Error: Incorrect padding`. We pad correctly.

2. The library aborts the ENTIRE listener on any exception while handling a data
   message (`_handle_data_message`). A single undecryptable/malformed message —
   e.g. a replayed backlog or housekeeping message whose crypto-key isn't a
   valid EC point ("Invalid EC key") — therefore permanently kills push, and
   since it dies before acking, the same message replays on every connect. We
   wrap `_handle_data_message` so a bad message is logged and skipped; the
   caller then acks it (so it stops replaying) and the listener keeps running.

3. `_handle_data_message` takes the `crypto-key` and `encryption` headers and
   blindly slices off `dh=` / `salt=`. Web Push headers may carry more than one
   parameter (`dh=...;p256ecdsa=...`, comma-separated lists, any order), and
   the extra text then lands in the base64 decode, giving a key of the wrong
   length and "Invalid EC key" on every real login push (issue #14). We
   normalise both headers to just their `dh` / `salt` value before the slice.
"""

import base64
import logging
import re

log = logging.getLogger(__name__)

_applied = False


def _b64pad(value):
    """Add the base64url padding the library omits."""
    return value + "=" * (-len(value) % 4)


_HEADER_PARAM = {"crypto-key": "dh", "encryption": "salt"}


def _header_param(header, name):
    """Return parameter `name` from a Web Push header such as `crypto-key`.

    Handles `;` and `,` separators, any parameter order, spaces and quotes.
    Returns None when the parameter is absent.
    """
    for part in re.split(r"[;,]", header or ""):
        key, sep, value = part.strip().partition("=")
        if sep and key.strip().lower() == name:
            return value.strip().strip('"')
    return None


def _normalise_header(key, value):
    """Rewrite a crypto-key / encryption header to `dh=<v>` / `salt=<v>` only.

    The library then strips the fixed prefix and gets exactly the value.
    """
    param = _HEADER_PARAM.get(key)
    if param is None or not isinstance(value, str):
        return value
    found = _header_param(value, param)
    if found is None:
        return value
    return f"{param}={found}"


def apply():
    """Replace the buggy _decrypt_raw_data with a padding-safe version. Idempotent."""
    global _applied
    if _applied:
        return
    try:
        from firebase_messaging import fcmpushclient as _fpc
        from cryptography.hazmat.backends import default_backend
        from cryptography.hazmat.primitives.serialization import load_der_private_key
        from http_ece import decrypt as http_decrypt
    except Exception:
        log.exception("fcm_patch: could not import firebase-messaging internals")
        return

    @staticmethod
    def _decrypt_raw_data(credentials, crypto_key_str, salt_str, raw_data):
        crypto_key = base64.urlsafe_b64decode(_b64pad(crypto_key_str).encode("ascii"))
        salt = base64.urlsafe_b64decode(_b64pad(salt_str).encode("ascii"))
        der_data = base64.urlsafe_b64decode(
            _b64pad(credentials["keys"]["private"]).encode("ascii")
        )
        secret = base64.urlsafe_b64decode(
            _b64pad(credentials["keys"]["secret"]).encode("ascii")
        )
        privkey = load_der_private_key(der_data, password=None, backend=default_backend())
        try:
            return http_decrypt(
                raw_data,
                salt=salt,
                private_key=privkey,
                dh=crypto_key,
                version="aesgcm",
                auth_secret=secret,
            )
        except Exception:
            # Lengths only, never the values: a valid push has a 65-byte key
            # starting with 0x04 and a 16-byte salt.
            log.warning(
                "fcm_patch: decrypt failed (crypto-key %d bytes, first byte %s; "
                "salt %d bytes; payload %d bytes)",
                len(crypto_key),
                f"0x{crypto_key[0]:02x}" if crypto_key else "-",
                len(salt),
                len(raw_data or b""),
            )
            raise

    _fpc.FcmPushClient._decrypt_raw_data = _decrypt_raw_data

    # Normalise multi-parameter crypto-key / encryption headers before the
    # library slices off its fixed `dh=` / `salt=` prefix.
    _orig_app_data = _fpc.FcmPushClient._app_data_by_key
    if not getattr(_orig_app_data, "_riot2fa_wrapped", False):

        def _app_data_by_key(self, p, key, do_not_raise=False):
            value = _orig_app_data(self, p, key, do_not_raise)
            if key in _HEADER_PARAM:
                normalised = _normalise_header(key, value)
                if normalised != value:
                    log.debug(
                        "fcm_patch: %s header had extra parameters %s",
                        key,
                        [x.strip().partition("=")[0] for x in re.split(r"[;,]", value)],
                    )
                return normalised
            return value

        _app_data_by_key._riot2fa_wrapped = True
        _fpc.FcmPushClient._app_data_by_key = _app_data_by_key

    # Make data-message handling resilient: one bad push must not kill the
    # listener. Returning normally lets the caller ack the message so it stops
    # replaying on every connect.
    _orig_handle = _fpc.FcmPushClient._handle_data_message
    if not getattr(_orig_handle, "_riot2fa_wrapped", False):

        def _safe_handle_data_message(self, msg):
            try:
                return _orig_handle(self, msg)
            except Exception:
                pid = getattr(msg, "persistent_id", None)
                log.warning(
                    "fcm_patch: skipping a push that could not be handled "
                    "(persistent_id=%s) — listener stays up",
                    pid,
                    exc_info=True,
                )
                return None

        _safe_handle_data_message._riot2fa_wrapped = True
        _fpc.FcmPushClient._handle_data_message = _safe_handle_data_message

    _applied = True
    log.debug("fcm_patch: applied padding-safe decrypt, header normalisation, resilient handling")

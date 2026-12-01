import base64
import json
import os
import unittest
from types import SimpleNamespace

import http_ece
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from firebase_messaging import fcmpushclient

from app.core import fcm_patch

fcm_patch.apply()


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _point(key):
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


class FcmPatchTest(unittest.TestCase):
    def setUp(self):
        receiver = ec.generate_private_key(ec.SECP256R1())
        self.auth_secret = os.urandom(16)
        self.credentials = {
            "gcm": {"app_id": "app"},
            "keys": {
                "private": _b64(
                    receiver.private_bytes(
                        serialization.Encoding.DER,
                        serialization.PrivateFormat.PKCS8,
                        serialization.NoEncryption(),
                    )
                ),
                "secret": _b64(self.auth_secret),
            },
        }
        self.receiver_point = _point(receiver)
        self.received = []

    def _push(self, crypto_key_fmt, encryption_fmt):
        sender = ec.generate_private_key(ec.SECP256R1())
        salt = os.urandom(16)
        payload = json.dumps({"suuid": "abc"}).encode()
        raw = http_ece.encrypt(
            payload,
            salt=salt,
            private_key=sender,
            dh=self.receiver_point,
            auth_secret=self.auth_secret,
            version="aesgcm",
        )
        dh = _b64(_point(sender))
        vapid = _b64(_point(ec.generate_private_key(ec.SECP256R1())))
        app_data = [
            SimpleNamespace(key="crypto-key", value=crypto_key_fmt.format(dh=dh, vapid=vapid)),
            SimpleNamespace(key="encryption", value=encryption_fmt.format(salt=_b64(salt))),
            SimpleNamespace(key="subtype", value="app"),
        ]
        return SimpleNamespace(
            app_data=app_data, raw_data=raw, persistent_id="p1",
            stream_id=1, last_stream_id_received=0, status=0,
        )

    def _client(self):
        client = fcmpushclient.FcmPushClient.__new__(fcmpushclient.FcmPushClient)
        client.credentials = self.credentials
        client.callback = lambda data, pid, ctx: self.received.append(data)
        client.callback_context = None
        client._log_warn_with_limit = lambda *a, **k: None
        client._log_verbose = lambda *a, **k: None
        client._reset_error_count = lambda *a, **k: None
        return client

    def test_header_shapes_decrypt(self):
        shapes = [
            ("dh={dh}", "salt={salt}"),
            ("dh={dh};p256ecdsa={vapid}", "salt={salt}"),
            ("p256ecdsa={vapid};dh={dh}", "salt={salt};rs=4096"),
            ("dh={dh}, p256ecdsa={vapid}", 'salt="{salt}"'),
        ]
        for crypto_key, encryption in shapes:
            with self.subTest(crypto_key=crypto_key, encryption=encryption):
                self.received.clear()
                self._client()._handle_data_message(self._push(crypto_key, encryption))
                self.assertEqual(self.received, [{"suuid": "abc"}])

    def test_header_param(self):
        self.assertEqual(fcm_patch._header_param("a=1; dh=XY", "dh"), "XY")
        self.assertIsNone(fcm_patch._header_param("p256ecdsa=XY", "dh"))
        self.assertEqual(fcm_patch._normalise_header("subtype", "x;y"), "x;y")


if __name__ == "__main__":
    unittest.main()

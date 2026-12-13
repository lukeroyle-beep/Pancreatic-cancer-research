#!/usr/bin/env python3
"""Exact-scope macOS Keychain access for the private reporting Site.

The provisioning CLI is held. This helper never enumerates
items, updates existing credentials, unlocks a keychain, or prints a secret.
Routine reads suppress interactive authentication and fail closed when locked.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import re
import sys

PROJECT_ID = "appgprj_6b0ff495782c8191abf070b008db3d35"
SITE_ORIGIN = "https://pancreatic-cancer-research-luke.luke-royle.chatgpt.site"
KEYCHAIN_SERVICE = "uk.lukeroyle.pdac.private-site-reporting"
KEYCHAIN_ACCOUNT = PROJECT_ID
TOKEN_ENVIRONMENT = "PDAC_SITE_SERVICE_TOKEN"
MAX_TOKEN_BYTES = 16384


class CredentialError(Exception):
    """An intentionally content-free, safe-to-report error."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def validate_token(token):
    if not isinstance(token, str) or not re.fullmatch(r"[\x21-\x7e]{16,16384}", token):
        raise CredentialError("invalid_service_credential")
    return token


def _status_error(status):
    # Never include native error text: it can contain private item metadata.
    return CredentialError({
        -25299: "credential_already_exists_no_change",
        -25300: "credential_not_found",
        -25308: "keychain_locked_or_interaction_required",
        -25293: "keychain_access_denied",
        -25291: "keychain_unavailable",
        -128: "keychain_access_cancelled",
    }.get(status, "keychain_operation_failed"))


class NativeKeychain:
    """Security.framework generic-password item, not a shell credential command."""

    def __init__(self):
        if sys.platform != "darwin":
            raise CredentialError("macos_keychain_required")
        try:
            self.security = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
            self.cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
            pointer = ctypes.c_void_p
            self.cf.CFStringCreateWithCString.argtypes = [pointer, ctypes.c_char_p, ctypes.c_uint32]
            self.cf.CFStringCreateWithCString.restype = pointer
            self.cf.CFDataCreate.argtypes = [pointer, pointer, ctypes.c_long]
            self.cf.CFDataCreate.restype = pointer
            self.cf.CFDictionaryCreate.argtypes = [pointer, ctypes.POINTER(pointer), ctypes.POINTER(pointer), ctypes.c_long, pointer, pointer]
            self.cf.CFDictionaryCreate.restype = pointer
            self.cf.CFRelease.argtypes = [pointer]
            self.cf.CFRelease.restype = None
            self.cf.CFGetTypeID.argtypes = [pointer]
            self.cf.CFGetTypeID.restype = ctypes.c_ulong
            self.cf.CFDataGetTypeID.argtypes = []
            self.cf.CFDataGetTypeID.restype = ctypes.c_ulong
            self.cf.CFDataGetLength.argtypes = [pointer]
            self.cf.CFDataGetLength.restype = ctypes.c_long
            self.cf.CFDataGetBytePtr.argtypes = [pointer]
            self.cf.CFDataGetBytePtr.restype = pointer
            self.security.SecItemAdd.argtypes = [pointer, ctypes.POINTER(pointer)]
            self.security.SecItemAdd.restype = ctypes.c_int32
            self.security.SecItemCopyMatching.argtypes = [pointer, ctypes.POINTER(pointer)]
            self.security.SecItemCopyMatching.restype = ctypes.c_int32
            self.security.SecKeychainSetUserInteractionAllowed.argtypes = [ctypes.c_ubyte]
            self.security.SecKeychainSetUserInteractionAllowed.restype = ctypes.c_int32
            # Applies only to this short-lived process; never changes login policy.
            status = self.security.SecKeychainSetUserInteractionAllowed(False)
            if status:
                raise _status_error(status)
        except (OSError, AttributeError, ValueError):
            raise CredentialError("keychain_api_unavailable") from None

    def _constant(self, name, library=None):
        try:
            return ctypes.c_void_p.in_dll(library or self.security, name).value
        except ValueError:
            raise CredentialError("keychain_api_unavailable") from None

    def _dictionary(self, entries):
        """Create a retaining CFDictionary; ownership of values stays explicit."""
        owned = []
        keys, values = [], []
        try:
            for name, kind, value in entries:
                keys.append(self._constant(name))
                if kind == "constant":
                    result = self._constant(value)
                elif kind == "boolean":
                    result = self._constant("kCFBooleanTrue" if value else "kCFBooleanFalse", self.cf)
                elif kind == "string":
                    result = self.cf.CFStringCreateWithCString(None, value.encode("utf-8"), 0x08000100)
                    owned.append(result)
                elif kind == "data":
                    encoded = value.encode("ascii")
                    buffer = ctypes.create_string_buffer(encoded)
                    result = self.cf.CFDataCreate(None, buffer, len(encoded))
                    owned.append(result)
                else:
                    raise CredentialError("keychain_query_invalid")
                if not result:
                    raise CredentialError("keychain_allocation_failed")
                values.append(result)
            key_array = (ctypes.c_void_p * len(keys))(*keys)
            value_array = (ctypes.c_void_p * len(values))(*values)
            # The exported symbols are callback structures: pass their addresses.
            key_callbacks = ctypes.addressof(ctypes.c_byte.in_dll(self.cf, "kCFTypeDictionaryKeyCallBacks"))
            value_callbacks = ctypes.addressof(ctypes.c_byte.in_dll(self.cf, "kCFTypeDictionaryValueCallBacks"))
            result = self.cf.CFDictionaryCreate(None, key_array, value_array, len(keys), key_callbacks, value_callbacks)
            if not result:
                raise CredentialError("keychain_allocation_failed")
            return result
        finally:
            for item in owned:
                if item:
                    self.cf.CFRelease(item)

    @staticmethod
    def _scope():
        return [
            ("kSecClass", "constant", "kSecClassGenericPassword"),
            ("kSecAttrService", "string", KEYCHAIN_SERVICE),
            ("kSecAttrAccount", "string", KEYCHAIN_ACCOUNT),
            ("kSecAttrSynchronizable", "boolean", False),
        ]

    def add(self, token):
        query = self._dictionary(self._scope() + [("kSecValueData", "data", validate_token(token))])
        try:
            status = self.security.SecItemAdd(query, None)
            if status:
                raise _status_error(status)
        finally:
            self.cf.CFRelease(query)

    def read(self):
        query = self._dictionary(self._scope() + [
            ("kSecMatchLimit", "constant", "kSecMatchLimitOne"),
            ("kSecReturnData", "boolean", True),
            ("kSecUseAuthenticationUI", "constant", "kSecUseAuthenticationUIFail"),
        ])
        data = ctypes.c_void_p()
        try:
            status = self.security.SecItemCopyMatching(query, ctypes.byref(data))
            if status:
                raise _status_error(status)
            if not data.value or self.cf.CFGetTypeID(data) != self.cf.CFDataGetTypeID():
                raise CredentialError("invalid_service_credential")
            length = self.cf.CFDataGetLength(data)
            if not 16 <= length <= MAX_TOKEN_BYTES:
                raise CredentialError("invalid_service_credential")
            try:
                return validate_token(ctypes.string_at(self.cf.CFDataGetBytePtr(data), length).decode("ascii"))
            except UnicodeError:
                raise CredentialError("invalid_service_credential") from None
        finally:
            if data.value:
                self.cf.CFRelease(data)
            self.cf.CFRelease(query)


def read_credential(*, allow_environment=False, provider, environ):
    environment = environ
    if allow_environment and TOKEN_ENVIRONMENT in environment:
        return validate_token(environment[TOKEN_ENVIRONMENT])
    return validate_token(provider.read())


def provision_credential(token, *, provider):
    token = validate_token(token)
    keychain = provider
    # SecItemAdd itself rejects duplicates. Never call SecItemUpdate/Delete.
    keychain.add(token)
    if keychain.read() != token:
        raise CredentialError("credential_provision_readback_failed")


def main(argv=None, *, stdin=None, provider=None):
    if provider is None or stdin is None:
        print(json.dumps({"ok": False, "status": "refused", "reason": "mac_reporting_held"}))
        return 2
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["provision"])
    parser.add_argument("--stdin", action="store_true", required=True, help="Read the existing supported service credential from standard input")
    args = parser.parse_args(argv)
    del args
    stream = stdin
    try:
        if getattr(stream, "isatty", lambda: False)():
            raise CredentialError("noninteractive_stdin_required")
        token = stream.read(MAX_TOKEN_BYTES + 2)
        if token.endswith("\n"):
            token = token[:-1]
        provision_credential(token, provider=provider)
        print(json.dumps({"ok": True, "credential_stored": "macos_keychain", "readback_verified": True, "scope": PROJECT_ID}))
        return 0
    except CredentialError as exc:
        print(json.dumps({"ok": False, "reason": exc.code}))
        return 1
    except Exception:
        print(json.dumps({"ok": False, "reason": "credential_provision_failed"}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

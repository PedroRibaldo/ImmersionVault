"""Encrypt small secrets (the Gemini key) with Windows DPAPI, tied to the current Windows user."""
from __future__ import annotations

import base64
import binascii
import ctypes
import sys
from ctypes import wintypes

_CRYPTPROTECT_UI_FORBIDDEN = 0x1
_DESCRIPTION = "ImmersionVault"


class SecretError(Exception):
    """The secret could not be encrypted or decrypted."""


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _api():
    if sys.platform != "win32":
        raise SecretError("DPAPI is only available on Windows")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    for fn in (crypt32.CryptProtectData, crypt32.CryptUnprotectData):
        fn.restype = wintypes.BOOL
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_Blob), wintypes.LPCWSTR, ctypes.POINTER(_Blob), ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_Blob), ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(_Blob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    return crypt32, kernel32


def _blob(data: bytes) -> tuple[_Blob, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def protect(text: str) -> str:
    crypt32, kernel32 = _api()
    blob_in, _keep = _blob(text.encode("utf-8"))
    blob_out = _Blob()
    if not crypt32.CryptProtectData(ctypes.byref(blob_in), _DESCRIPTION, None, None, None,
                                    _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out)):
        raise SecretError(f"CryptProtectData failed ({ctypes.GetLastError()})")
    try:
        return base64.b64encode(ctypes.string_at(blob_out.pbData, blob_out.cbData)).decode("ascii")
    finally:
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))


def unprotect(token: str) -> str:
    crypt32, kernel32 = _api()
    try:
        data = base64.b64decode(token, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SecretError("not a valid protected value") from exc
    blob_in, _keep = _blob(data)
    blob_out = _Blob()
    if not crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None,
                                      _CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(blob_out)):
        raise SecretError("this value can't be decrypted on this Windows account")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SecretError("decrypted value is not text") from exc
    finally:
        kernel32.LocalFree(ctypes.cast(blob_out.pbData, ctypes.c_void_p))

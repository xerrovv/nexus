"""Registry access behind an interface so logic is testable without Windows."""
from __future__ import annotations

from typing import Protocol

MISSING = None


class RegistryBackend(Protocol):
    """Minimal registry API."""

    def get(self, path: str, name: str) -> int | str | None: ...
    def set_dword(self, path: str, name: str, value: int) -> None: ...
    def delete(self, path: str, name: str) -> None: ...
    def list_values(self, path: str) -> dict[str, object]: ...
    def set_binary(self, path: str, name: str, value: bytes) -> None: ...


class WinRegistry:
    """Real backend using winreg. Paths look like 'HKCU\\Software\\...'."""

    def _split(self, path: str):  # type: ignore[no-untyped-def]
        import winreg

        hive, _, sub = path.partition("\\")
        hives = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}
        if hive not in hives:
            raise ValueError(f"Unsupported hive: {hive}")
        return hives[hive], sub

    def get(self, path: str, name: str) -> int | str | None:
        import winreg

        hive, sub = self._split(path)
        try:
            with winreg.OpenKey(hive, sub) as key:
                return winreg.QueryValueEx(key, name)[0]  # type: ignore[no-any-return]
        except OSError:
            return None

    def set_dword(self, path: str, name: str, value: int) -> None:
        import winreg

        hive, sub = self._split(path)
        with winreg.CreateKeyEx(hive, sub, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, int(value))

    def delete(self, path: str, name: str) -> None:
        import winreg

        hive, sub = self._split(path)
        try:
            with winreg.OpenKey(hive, sub, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, name)
        except OSError:
            pass

    def list_values(self, path: str) -> dict[str, object]:
        """All values of a key (empty dict if the key is missing)."""
        import winreg

        hive, sub = self._split(path)
        out: dict[str, object] = {}
        try:
            with winreg.OpenKey(hive, sub) as key:
                i = 0
                while True:
                    try:
                        name, val, _ = winreg.EnumValue(key, i)
                    except OSError:
                        break
                    out[name] = val
                    i += 1
        except OSError:
            pass
        return out

    def list_subkeys(self, path: str) -> list[str]:
        import winreg

        hive, sub = self._split(path)
        names: list[str] = []
        try:
            with winreg.OpenKey(hive, sub) as key:
                i = 0
                while True:
                    try:
                        names.append(winreg.EnumKey(key, i))
                    except OSError:
                        break
                    i += 1
        except OSError:
            pass
        return names

    def set_binary(self, path: str, name: str, value: bytes) -> None:
        import winreg

        hive, sub = self._split(path)
        with winreg.CreateKeyEx(hive, sub, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_BINARY, value)

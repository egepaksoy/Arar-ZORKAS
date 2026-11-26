# Arar — Geliştiren: ZORKAS A.Ş.
"""Network denial at application entry and file-system path validation."""
from pathlib import Path
import socket


def install_network_guard():
    def denied(*args, **kwargs):
        raise PermissionError('Arar çevrimdışı çalışır. Ağ bağlantısı engellendi.')

    class OfflineSocket(socket.socket):
        def __init__(self, *args, **kwargs):
            denied()

    socket.socket = OfflineSocket
    socket.SocketType = OfflineSocket
    for name in ('create_connection', 'create_server', 'getaddrinfo', 'gethostbyname',
                 'gethostbyname_ex', 'gethostbyaddr','getnameinfo'):
        setattr(socket, name, denied)


def local_path(value, *, must_exist=False):
    r"""Validate and resolve a file-system path chosen by the user.

    Local disks, mapped network drives (Z:\...) and shared folders on other
    computers in the network (\\server\share\...) are allowed. Windows and
    Linux reach them through the operating system's file system, not through
    a socket opened by Arar, so the network guard above stays in force.
    URLs and Windows device paths (\\.\..., \\?\GLOBALROOT...) are refused.
    """
    raw = str(value)
    if '://' in raw or raw.lower().startswith('file:'):
        raise ValueError('İnternet adresleri kullanılamaz. Bir dosya veya klasör konumu seçin.')
    normalized = raw.replace('/', '\\').lower()
    if normalized.startswith(('\\\\.\\', '\\\\?\\globalroot')):
        raise ValueError('Aygıt yolları desteklenmez. Bir dosya veya klasör konumu seçin.')
    return Path(raw).expanduser().absolute().resolve(strict=must_exist)

"""Allow one running instance; a second launch asks the first to show its window."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

SERVER_NAME = "ImmersionVault-single-instance"


class SingleInstance(QObject):
    show_requested = Signal()

    def __init__(self):
        super().__init__()
        self._server: QLocalServer | None = None

    def try_acquire(self) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(SERVER_NAME)
        if socket.waitForConnected(300):
            socket.write(b"show")
            socket.waitForBytesWritten(300)
            socket.disconnectFromServer()
            return False
        QLocalServer.removeServer(SERVER_NAME)
        self._server = QLocalServer(self)
        self._server.listen(SERVER_NAME)
        self._server.newConnection.connect(self._on_connection)
        return True

    def _on_connection(self) -> None:
        connection = self._server.nextPendingConnection()
        if connection is not None:
            connection.disconnectFromServer()
        self.show_requested.emit()

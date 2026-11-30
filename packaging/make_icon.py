"""Render the app's 'IV' icon (same drawing as the tray icon) to a multi-size .ico."""
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

from immersionvault.ui.theme import make_app_icon

out = Path(sys.argv[1])
app = QGuiApplication(sys.argv[:1])
pixmap = make_app_icon().pixmap(256, 256)
buffer = QBuffer()
buffer.open(QIODevice.OpenModeFlag.WriteOnly)
pixmap.save(buffer, "PNG")
png = out.with_suffix(".png")
png.write_bytes(bytes(buffer.data()))
Image.open(png).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
png.unlink()
print("icon:", out)

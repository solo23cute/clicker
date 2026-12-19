"""System tray icon, like the Roamies tray menu. Fails quietly if pystray is missing."""

import threading


def _make_icon_image():
    from PIL import Image, ImageDraw

    try:
        import io
        from . import phone
        data = phone.icon_png(64)
        if data:
            return Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception:
        pass
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((3, 3, 61, 61), fill=(4, 18, 31, 255), outline=(14, 116, 144, 255))
    draw.ellipse((10, 10, 54, 54), fill=(14, 116, 144, 255), outline=(34, 211, 238, 255), width=2)
    draw.ellipse((22, 22, 42, 42), fill=(165, 243, 252, 255))
    draw.ellipse((28, 28, 36, 36), fill="white")
    return image


def start_tray(app):
    """Start the tray icon in a background thread. Return the icon or None."""
    try:
        import pystray
    except Exception:
        return None

    def post(fn):
        app.post(fn)

    menu = pystray.Menu(
        pystray.MenuItem("Open Jarvis screen", lambda _icon, _item: post(app.open_jarvis), default=True),
        pystray.MenuItem("Mini Jarvis (tiny top screen)", lambda _icon, _item: post(getattr(app, "toggle_mini", app.open_jarvis))),
        pystray.MenuItem("Ask Clicker", lambda _icon, _item: post(app.open_bar)),
        pystray.MenuItem("Open Clicker Panel", lambda _icon, _item: post(app.open_panel)),
        pystray.MenuItem("Settings", lambda _icon, _item: post(app.open_settings)),
        pystray.MenuItem("Show phone link and code", lambda _icon, _item: post(getattr(app, "show_phone_link", app.copy_phone_link))),
        pystray.MenuItem("Stop", lambda _icon, _item: post(app.close_all)),
        pystray.MenuItem("Quit Clicker", lambda _icon, _item: post(app.quit_app)),
    )
    try:
        icon = pystray.Icon("Clicker", _make_icon_image(), "Clicker", menu)
        threading.Thread(target=icon.run, daemon=True).start()
        return icon
    except Exception:
        return None

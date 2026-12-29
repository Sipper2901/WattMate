"""Navne, der bruges flere steder."""

DOMAIN = "wattmate"
PANEL_URL = "wattmate"
STATIC_URL = "/wattmate_static"
STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1
SIGNAL = f"{DOMAIN}_changed"
EVENT_DONE = f"{DOMAIN}_run_done"
STARTED = "WATTMATE_STARTED:"
EVENT_BATTERY = f"{DOMAIN}_battery"
EVENT_ODD = f"{DOMAIN}_using_more"
FLOWS = ("water", "heat")  # det, der ikke er strøm, på siden med forbrug
BACKUP = 1  # udgaven af indholdet i en backup

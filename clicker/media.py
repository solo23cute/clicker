"""Music and media control for Clicker: media keys plus opening music searches in the browser."""

import urllib.parse
import webbrowser

_KEYS = {
    "play_pause": "playpause",
    "play": "playpause",
    "pause": "playpause",
    "toggle": "playpause",
    "next": "nexttrack",
    "skip": "nexttrack",
    "previous": "prevtrack",
    "prev": "prevtrack",
    "last": "prevtrack",
    "mute": "volumemute",
    "volume_up": "volumeup",
    "louder": "volumeup",
    "volume_down": "volumedown",
    "quieter": "volumedown",
}


def control(action, query="", service="youtube", opener=None, key_press=None):
    """Control playback or open a music search. Returns a text result."""
    act = str(action or "").strip().lower().replace("-", "_").replace(" ", "_")
    if act in ("play_music", "music", "search", "open", "play_song"):
        query = " ".join(str(query or "").split()).strip()
        if not query:
            return "Tell me what song, artist or playlist to play."
        service_name = str(service or "youtube").strip().lower()
        if service_name in ("spotify",):
            url = "https://open.spotify.com/search/" + urllib.parse.quote(query)
            label = "Spotify"
        elif service_name in ("soundcloud",):
            url = "https://soundcloud.com/search?q=" + urllib.parse.quote(query)
            label = "SoundCloud"
        else:
            url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
            label = "YouTube"
        opener = opener or webbrowser.open
        opener(url)
        return ("Opened %s search for '%s' in the browser. Pick the song and press play. "
                "To pause or skip later, say pause music or next song." % (label, query[:120]))
    key = _KEYS.get(act)
    if not key:
        return "Unknown media action. Use play_music, play_pause, next, previous, mute, volume_up or volume_down."
    if key_press is None:
        from . import automation
        key_press = automation.press_key
    key_press(key)
    labels = {
        "playpause": "Toggled play and pause.",
        "nexttrack": "Skipped to the next track.",
        "prevtrack": "Went to the previous track.",
        "volumemute": "Toggled mute.",
        "volumeup": "Turned the volume up.",
        "volumedown": "Turned the volume down.",
    }
    return labels.get(key, "Sent the media key.")


def execute_media(args):
    return control(args.get("action", "play_pause"), args.get("query", "") or args.get("song", ""),
                   args.get("service", "youtube"))

"""VoicePipe managed API server (requires `voicepipe[server]` extras)."""


def get_app():
    from voicepipe.api.server import app
    return app

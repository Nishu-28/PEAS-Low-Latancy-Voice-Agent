"""Optional LiveKit Egress wrapper for recording interviews to S3."""
import os

from livekit import api


async def start_room_recording(room: str) -> str | None:
    """Start a room composite egress if S3 env is configured. Returns egress_id."""
    if not os.environ.get("S3_BUCKET"):
        return None

    lkapi = api.LiveKitAPI(
        url=os.environ["LIVEKIT_URL"],
        api_key=os.environ["LIVEKIT_API_KEY"],
        api_secret=os.environ["LIVEKIT_API_SECRET"],
    )
    try:
        req = api.RoomCompositeEgressRequest(
            room_name=room,
            audio_only=True,
            file_outputs=[api.EncodedFileOutput(
                file_type=api.EncodedFileType.OGG,
                filepath=f"{room}.ogg",
                s3=api.S3Upload(
                    access_key=os.environ["S3_ACCESS_KEY"],
                    secret=os.environ["S3_SECRET"],
                    region=os.environ.get("S3_REGION", "us-east-1"),
                    bucket=os.environ["S3_BUCKET"],
                ),
            )],
        )
        info = await lkapi.egress.start_room_composite_egress(req)
        return info.egress_id
    finally:
        await lkapi.aclose()


async def stop_recording(egress_id: str):
    lkapi = api.LiveKitAPI(
        url=os.environ["LIVEKIT_URL"],
        api_key=os.environ["LIVEKIT_API_KEY"],
        api_secret=os.environ["LIVEKIT_API_SECRET"],
    )
    try:
        await lkapi.egress.stop_egress(api.StopEgressRequest(egress_id=egress_id))
    finally:
        await lkapi.aclose()

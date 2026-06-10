from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse, Connect
from twilio.rest import Client
from elevenlabs.client import ElevenLabs

import os
import json
import base64
import websockets
import asyncio
import re

from rapidfuzz import fuzz

from services.gemini_service import get_ai_response, end_call


app = FastAPI()



END_PHRASES = [
    "goodbye",
    "good bye",
    "bye",
    "bye bye",
    "talk to you later",
    "that's all",
    "that is all",
    "nothing else",
    "no that's all",
    "end the call",
    "disconnect the call",
    "cut the call",
    "hang up",
    "you can disconnect",
    "you can hang up",
    "please disconnect",
    "please hang up"
]


def is_conversation_end(text: str) -> bool:
    if not text:
        return False
    

    cleaned = text.lower()
    cleaned = re.sub(r"[^a-z0-9\s']", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()

    print("CHECKING END PHRASE FOR:", cleaned)


    if len(cleaned) <= 3:
        return False


    for phrase in END_PHRASES:
        pattern = rf"\b{re.escape(phrase)}\b"

        if re.search(pattern, cleaned):
            print("END PHRASE MATCHED:", phrase)
            return True


    if len(cleaned.split()) <= 4:
        for phrase in END_PHRASES:
            length_difference = abs(len(cleaned) - len(phrase))

            if length_difference <= 5:
                score = fuzz.ratio(phrase, cleaned)

                if score >= 85:
                    print("FUZZY END PHRASE MATCHED:", phrase, "SCORE:", score)
                    return True

    return False




eleven_client = ElevenLabs(
    api_key=os.getenv("ELEVENLABS_API_KEY")
)

twilio_client = Client(
    os.getenv("TWILIO_ACCOUNT_SID"),
    os.getenv("TWILIO_AUTH_TOKEN")
)


def elevenlabs_tts_ulaw(text: str) -> str:
    audio = eleven_client.text_to_speech.convert(
        voice_id="EXAVITQu4vr4xnSDxMaL",
        model_id="eleven_multilingual_v2",
        text=text,
        output_format="ulaw_8000"
    )

    audio_bytes = b""

    if isinstance(audio, bytes):
        audio_bytes = audio
    else:
        for chunk in audio:
            audio_bytes += chunk

    return base64.b64encode(audio_bytes).decode("utf-8")


@app.get("/")
def home():
    return {"message": "AI Call Assistant Running"}




@app.websocket("/media-stream")
async def media_stream(websocket: WebSocket):
    await websocket.accept()

    final_transcript_buffer = []

    stream_sid = None
    call_sid = None

    waiting_to_hangup = False
    call_already_ending = False

    DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

    DEEPGRAM_URL = (
        "wss://api.deepgram.com/v1/listen"
        "?encoding=mulaw"
        "&sample_rate=8000"
        "&model=nova-3"
        "&language=en-US"
        "&interim_results=true"
        "&smart_format=true"
        "&utterance_end_ms=1000"
    )

    headers = {
        "Authorization": f"Token {DEEPGRAM_API_KEY}"
    }

    async with websockets.connect(
        DEEPGRAM_URL,
        additional_headers=headers
    ) as dg_ws:


        async def send_ai_audio(text: str, mark_name: str = "ai_reply_done"):
            nonlocal stream_sid

            if not stream_sid:
                print("streamSid not found yet")
                return

            audio_payload = await asyncio.to_thread(elevenlabs_tts_ulaw, text)

            await websocket.send_text(json.dumps({
                "event": "media",
                "streamSid": stream_sid,
                "media": {
                    "payload": audio_payload
                }
            }))

            await websocket.send_text(json.dumps({
                "event": "mark",
                "streamSid": stream_sid,
                "mark": {
                    "name": mark_name
                }
            }))


        async def hangup_twilio_call():
            nonlocal call_sid, call_already_ending

            if call_already_ending:
                return

            call_already_ending = True

            print("Hanging up call...")
            end_call()

            if call_sid:
                await asyncio.to_thread(
                    twilio_client.calls(call_sid).update,
                    status="completed"
                )
            else:
                print("callSid not found. Closing websocket only.")
                await websocket.close()


        async def handle_user_turn(full_text: str):
            nonlocal waiting_to_hangup, call_already_ending

            if call_already_ending:
                return

            full_text = full_text.strip()

            if not full_text:
                return

            print("USER COMPLETE:", full_text)


            if is_conversation_end(full_text):
                print("Conversation end phrase detected")

                waiting_to_hangup = True

                await send_ai_audio(
                    "Okay, thank you. Goodbye.",
                    mark_name="goodbye_done"
                )

                return

            reply = await asyncio.to_thread(get_ai_response, full_text)

            print("AI:", reply)

            await send_ai_audio(reply)



        async def deepgram_receiver():
            nonlocal final_transcript_buffer

            async for msg in dg_ws:
                try:
                    data = json.loads(msg)

                    if data.get("type") == "UtteranceEnd":
                        full_text = " ".join(final_transcript_buffer).strip()
                        final_transcript_buffer = []

                        if full_text:
                            await handle_user_turn(full_text)

                        continue

                    transcript = (
                        data.get("channel", {})
                            .get("alternatives", [{}])[0]
                            .get("transcript", "")
                    )

                    is_final = data.get("is_final", False)

                    if transcript:
                        if is_final:
                            print("FINAL:", transcript)
                            final_transcript_buffer.append(transcript)
                        else:
                            print("INTERIM:", transcript)

                except Exception as e:
                    print("Deepgram error:", e)


        async def twilio_receiver():
            nonlocal stream_sid, call_sid, waiting_to_hangup

            while True:
                try:
                    msg = await websocket.receive_text()
                    data = json.loads(msg)

                    event_type = data.get("event")

                    if event_type == "start":
                        stream_sid = data["start"]["streamSid"]
                        call_sid = data["start"].get("callSid")

                        print("STREAM SID:", stream_sid)
                        print("CALL SID:", call_sid)

                    elif event_type == "media":
                        audio = base64.b64decode(data["media"]["payload"])
                        await dg_ws.send(audio)

                    elif event_type == "mark":
                        mark_name = data.get("mark", {}).get("name")
                        print("MARK RECEIVED:", mark_name)

                        if waiting_to_hangup and mark_name == "goodbye_done":
                            await hangup_twilio_call()
                            break

                    elif event_type == "stop":
                        print("Call ended by Twilio")
                        end_call()
                        break

                except Exception as e:
                    print("Twilio stream error:", e)
                    break

        deepgram_task = asyncio.create_task(deepgram_receiver())
        twilio_task = asyncio.create_task(twilio_receiver())

        done, pending = await asyncio.wait(
            [deepgram_task, twilio_task],
            return_when=asyncio.FIRST_COMPLETED
        )

        for task in pending:
            task.cancel()


@app.post("/voice")
async def voice():
    response = VoiceResponse()

    connect = Connect()

    connect.stream(
        url="wss://unhelved-carri-consentingly.ngrok-free.dev/media-stream"
    )

    response.append(connect)

    print(str(response))

    return Response(
        str(response),
        media_type="application/xml"
    )


@app.post("/call-status")
async def call_status(request: Request):
    form = await request.form()
    status = form.get("CallStatus")

    if status == "completed":
        print("\nCall ended.\n")
        end_call()

    return "ok"





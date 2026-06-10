from twilio.rest import Client
import os
from dotenv import load_dotenv

load_dotenv()

account_sid = os.getenv("TWILIO_ACCOUNT_SID")
auth_token = os.getenv("TWILIO_AUTH_TOKEN")

print("SID", account_sid, auth_token)

client = Client(account_sid, auth_token)

call = client.calls.create(
    # to="+918183003081",     
    to="+916386659024",       
    from_="+12272406170",
    url="https://unhelved-carri-consentingly.ngrok-free.dev/voice"
)

print("Call SID:", call.sid)
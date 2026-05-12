from fastapi import FastAPI, Request, Response
from fastapi.responses import PlainTextResponse

import config
from bot.handler import handle_message
from services.whatsapp import WhatsAppService

app = FastAPI()
wa = WhatsAppService()


@app.get("/")
async def health():
    return {"status": "ok"}


@app.get("/webhook")
async def verify_webhook(request: Request):
    params = dict(request.query_params)
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == config.WEBHOOK_VERIFY_TOKEN:
        return PlainTextResponse(content=challenge)
    return Response(status_code=403)


@app.post("/webhook")
async def receive_webhook(request: Request):
    try:
        form = await request.form()
        phone = form.get("From", "").replace("whatsapp:", "")
        body = form.get("Body", "").strip()

        if not phone:
            return PlainTextResponse(content="", status_code=200)

        # Construire un message compatible avec le handler
        message = {
            "type": "text",
            "text": {"body": body},
            "id": form.get("MessageSid", ""),
        }

        await handle_message(phone, message, wa)

    except Exception as e:
        print(f"[Webhook] Exception: {e}")

    return PlainTextResponse(content="", status_code=200)

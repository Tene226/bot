import httpx
import config


class WhatsAppService:
    def __init__(self):
        self._base_url = f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Messages.json"
        self._from = f"whatsapp:{config.TWILIO_WHATSAPP_FROM}"

    async def send_text(self, to: str, text: str):
        await self._post(to, text)

    async def send_list(self, to: str, body: str, button_label: str, sections: list):
        # Twilio sandbox ne supporte pas les messages interactifs — fallback texte numéroté
        lines = [body, ""]
        n = 1
        for section in sections:
            for row in section.get("rows", []):
                desc = f" — {row['description']}" if row.get("description") else ""
                lines.append(f"{n}. {row['title']}{desc}")
                row["_num"] = n
                n += 1
        lines.append(f"\n_(Répondez avec le numéro de votre choix)_")
        await self._post(to, "\n".join(lines))

    async def send_buttons(self, to: str, body: str, buttons: list):
        # Fallback texte numéroté
        lines = [body, ""]
        for i, b in enumerate(buttons[:3], 1):
            lines.append(f"{i}. {b['title']}")
        lines.append("\n_(Répondez avec le numéro de votre choix)_")
        await self._post(to, "\n".join(lines))

    async def mark_read(self, message_id: str):
        pass  # Twilio ne supporte pas mark_read

    async def _post(self, to: str, text: str):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    self._base_url,
                    data={
                        "From": self._from,
                        "To": f"whatsapp:{to}",
                        "Body": text,
                    },
                    auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
                )
                if resp.status_code >= 400:
                    print(f"[Twilio] Erreur HTTP {resp.status_code}: {resp.text}")
        except Exception as e:
            print(f"[Twilio] Exception: {e}")

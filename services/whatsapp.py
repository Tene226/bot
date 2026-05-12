import httpx
import config


def _format_numbered(header: str, items: list[str]) -> str:
    lines = [header, ""]
    for i, item in enumerate(items, 1):
        lines.append(f"{i}. {item}")
    lines.append("\n_(Répondez avec le numéro de votre choix)_")
    return "\n".join(lines)


class WhatsAppService:
    def __init__(self):
        self._base_url = f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_ACCOUNT_SID}/Messages.json"
        self._from = f"whatsapp:{config.TWILIO_WHATSAPP_FROM}"
        self._auth = (config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
        self._client = httpx.AsyncClient(timeout=10.0)

    async def close(self):
        await self._client.aclose()

    async def send_text(self, to: str, text: str):
        await self._post(to, text)

    async def send_list(self, to: str, body: str, _button_label: str, sections: list) -> list:
        items = []
        numbered_sections = []
        n = 1
        for section in sections:
            numbered_rows = []
            for row in section.get("rows", []):
                desc = f" — {row['description']}" if row.get("description") else ""
                items.append(f"{row['title']}{desc}")
                numbered_rows.append({**row, "_num": n})
                n += 1
            numbered_sections.append({**section, "rows": numbered_rows})

        await self._post(to, _format_numbered(body, items))
        return numbered_sections

    async def send_buttons(self, to: str, body: str, buttons: list):
        items = [b["title"] for b in buttons[:3]]
        await self._post(to, _format_numbered(body, items))

    async def mark_read(self, message_id: str):
        pass  # Twilio ne supporte pas mark_read

    async def _post(self, to: str, text: str):
        to_normalized = to if to.startswith("whatsapp:") else f"whatsapp:{to}"
        resp = await self._client.post(
            self._base_url,
            data={"From": self._from, "To": to_normalized, "Body": text},
            auth=self._auth,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"[Twilio] Erreur HTTP {resp.status_code}: {resp.text}")

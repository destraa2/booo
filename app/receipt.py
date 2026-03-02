from __future__ import annotations

from io import BytesIO
from urllib.parse import parse_qs

import aiohttp
from PIL import Image


def decode_qr_local(image_bytes: bytes) -> str | None:
    try:
        from pyzbar.pyzbar import decode  # type: ignore
    except Exception:
        return None

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            decoded = decode(image)
            if not decoded:
                return None
            return decoded[0].data.decode("utf-8", errors="ignore")
    except Exception:
        return None


def parse_qr_meta(qr_raw: str) -> dict[str, str]:
    if "?" not in qr_raw:
        return {}
    query = qr_raw.split("?", maxsplit=1)[1]
    parsed = parse_qs(query)
    return {key: values[0] for key, values in parsed.items() if values}


def _extract_items_from_payload(payload: dict) -> list[dict[str, str]]:
    candidates = []

    if "items" in payload and isinstance(payload["items"], list):
        candidates = payload["items"]
    else:
        for key in ("data", "json", "ticket", "document", "receipt", "check"):
            node = payload.get(key)
            if isinstance(node, dict):
                nested = _extract_items_from_payload(node)
                if nested:
                    candidates = nested
                    break
            if isinstance(node, list):
                candidates = node
                break

    normalized: list[dict[str, str]] = []
    for item in candidates:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("product_name") or "").strip()
        quantity = str(item.get("quantity") or item.get("qty") or "").strip()
        if name:
            normalized.append({"name": name, "quantity": quantity})
    return normalized


async def fetch_receipt_items(
    qr_raw: str, api_url: str, api_token: str
) -> list[dict[str, str]]:
    if not api_token.strip():
        return []

    request_body = {"qrraw": qr_raw, "token": api_token}
    request_headers = {"Content-Type": "application/json"}

    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(
                api_url, json=request_body, headers=request_headers, timeout=20
            ) as response:
                if response.status >= 400:
                    return []
                payload = await response.json(content_type=None)
        except Exception:
            return []

    if not isinstance(payload, dict):
        return []
    return _extract_items_from_payload(payload)

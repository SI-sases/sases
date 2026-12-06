"""Optional visual grounding through the configured vision API."""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.request

from PIL import Image


def available() -> bool:
    return bool(os.environ.get("SASES_VISION_KEY") and os.environ.get("SASES_VISION_URL"))


def ground(image: Image.Image, target: str) -> dict:
    if not available():
        return {"ok": False, "error": "vision_not_configured"}
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    prompt = ("Return JSON only: {\"point\":[x,y]} for the center of the UI target: "
              + target + ". Coordinates are image pixels.")
    body = {
        "model": os.environ.get("SASES_VISION_MODEL", "kimi-k2.6"),
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}},
        ]}],
        "temperature": 0,
    }
    req = urllib.request.Request(
        os.environ["SASES_VISION_URL"], data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + os.environ["SASES_VISION_KEY"]})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = data["choices"][0]["message"]["content"]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return {"ok": False, "error": "vision_no_json", "raw": text[:200]}
    parsed = json.loads(text[start:end + 1])
    point = parsed.get("point")
    if not point or len(point) != 2:
        return {"ok": False, "error": "vision_no_point", "raw": text[:200]}
    return {"ok": True, "point": [int(point[0]), int(point[1])]}

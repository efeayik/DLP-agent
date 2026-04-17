import os
import logging
import time
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Header
from typing import Optional, List
from app.models.schemas import AnalyzeRequest, AnalyzeResponse
from app.services.classifier import classify_content
from app.services.file_parser import parse_file, get_file_type

logger = logging.getLogger("dlp.routes")
router = APIRouter()

VALID_API_KEY = os.environ.get("DLP_API_KEY", "dlp-agent-secret-key-2024")

connected_clients: List = []
recent_events: List[dict] = []
MAX_RECENT_EVENTS = 50

last_requests: dict = {}
DEDUP_WINDOW = 3

stats = {
    "total_scans": 0,
    "total_detections": 0,
    "total_blocks": 0,
    "total_alerts": 0,
}


def verify_api_key(api_key: Optional[str]):
    if not api_key:
        raise HTTPException(status_code=401, detail="API Key eksik.")
    if api_key != VALID_API_KEY:
        raise HTTPException(status_code=401, detail="Gecersiz API Key.")


def is_duplicate(file_path: str) -> bool:
    now = time.time()
    if file_path in last_requests:
        if now - last_requests[file_path] < DEDUP_WINDOW:
            return True
    last_requests[file_path] = now
    return False


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_file(request: AnalyzeRequest, x_api_key: Optional[str] = Header(None)):
    verify_api_key(x_api_key)

    if is_duplicate(request.file_path):
        return AnalyzeResponse(
            file_path=request.file_path, risk_score=0.0, risk_level="LOW",
            action="allow", detections=[], detection_count=0,
            timestamp=datetime.now(timezone.utc).isoformat(),
            message="Tekrarlanan istek atlandi.",
            file_type="TEXT", extracted_chars=0,
        )

    file_type = get_file_type(request.file_path)
    logger.info(f"[ISTEK] {file_type} dosyasi: {request.file_path}, Agent: {request.agent_id}")

    stats["total_scans"] += 1

    extracted_text = parse_file(
        file_path=request.file_path,
        content=request.content,
        is_binary=request.is_binary or False,
    )

    if not extracted_text or not extracted_text.strip():
        return AnalyzeResponse(
            file_path=request.file_path, risk_score=0.0, risk_level="LOW",
            action="allow", detections=[], detection_count=0,
            timestamp=datetime.now(timezone.utc).isoformat(),
            message=f"Dosya icerigi bos veya okunamadi ({file_type}).",
            file_type=file_type, extracted_chars=0,
        )

    try:
        detections, risk_score, risk_level, action = classify_content(extracted_text)
    except Exception as e:
        logger.error(f"[HATA] Siniflandirma hatasi: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    stats["total_detections"] += len(detections)
    if action == "block":
        stats["total_blocks"] += 1
    elif action == "alert":
        stats["total_alerts"] += 1

    if not detections:
        message = f"Hassas veri tespit edilmedi ({file_type}, {len(extracted_text)} karakter)."
    else:
        types_found = set(d.data_type for d in detections)
        message = f"{len(detections)} hassas veri ({file_type}) tespit edildi ({', '.join(types_found)}). Aksiyon: {action.upper()}."

    response = AnalyzeResponse(
        file_path=request.file_path, risk_score=risk_score, risk_level=risk_level,
        action=action, detections=detections, detection_count=len(detections),
        timestamp=datetime.now(timezone.utc).isoformat(), message=message,
        file_type=file_type, extracted_chars=len(extracted_text),
    )

    event_data = {
        "file_path": request.file_path,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "action": action,
        "detection_count": len(detections),
        "detections": [{"data_type": d.data_type, "value": d.value} for d in detections],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent_id": request.agent_id,
        "file_type": file_type,
        "extracted_chars": len(extracted_text),
    }
    recent_events.insert(0, event_data)
    if len(recent_events) > MAX_RECENT_EVENTS:
        recent_events.pop()

    import json
    for client in connected_clients[:]:
        try:
            await client.send_text(json.dumps(event_data))
        except Exception:
            connected_clients.remove(client)

    logger.info(f"[SONUC] {file_type} {request.file_path} -> Risk: {risk_score}, Aksiyon: {action}")
    return response


@router.get("/events")
async def get_recent_events():
    return {"events": recent_events, "stats": stats}


@router.get("/stats")
async def get_stats():
    return stats
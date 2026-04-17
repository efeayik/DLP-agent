import json
import logging
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from app.routes.analyze import router as analyze_router, connected_clients

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-15s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("logs/dlp_backend.log"),
    ],
)
logger = logging.getLogger("dlp.main")

app = FastAPI(
    title="DLP Backend - AI Engine",
    description="Entegre Bulut ve Uc Nokta Veri Kaybi Onleme Sistemi",
    version="0.4.0",
)

# CORS - Dashboard'un backend'e erisimi icin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analyze_router, tags=["Analiz"])


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.append(websocket)
    logger.info(f"[WS] Dashboard baglandi. Toplam: {len(connected_clients)}")
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connected_clients.remove(websocket)
        logger.info(f"[WS] Dashboard ayrildi. Toplam: {len(connected_clients)}")


@app.get("/health")
async def health_check():
    return {"status": "running", "service": "DLP Backend", "version": "0.4.0"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
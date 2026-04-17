from pydantic import BaseModel
from typing import List, Optional


class AnalyzeRequest(BaseModel):
    file_path: str
    event_type: Optional[str] = "UNKNOWN"
    content: str
    timestamp: Optional[str] = None
    agent_id: Optional[str] = "unknown-agent"
    is_binary: Optional[bool] = False  # True ise content base64 encoded
    file_type: Optional[str] = None    # TEXT, PDF, DOCX, XLSX, IMAGE


class Detection(BaseModel):
    data_type: str
    value: str
    position: int


class AnalyzeResponse(BaseModel):
    file_path: str
    risk_score: float
    risk_level: str
    action: str
    detections: List[Detection]
    detection_count: int
    timestamp: str
    message: str
    file_type: Optional[str] = "TEXT"
    extracted_chars: Optional[int] = 0
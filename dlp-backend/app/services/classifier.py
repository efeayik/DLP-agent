"""
DLP Backend - Genisletilmis Siniflandirma Servisi (v2)
11 farkli hassas veri turu icin regex + validasyon.
"""

import re
import logging
from typing import List, Tuple
from app.models.schemas import Detection

logger = logging.getLogger("dlp.classifier")


# ============================================================
# HASSAS VERI DESENLERI
# ============================================================
# severity: 0.0 - 1.0 arasi, veri turunun hassasiyeti
# category: raporlama ve gruplama icin
# ============================================================

PATTERNS = {
    "TC_KIMLIK": {
        "regex": re.compile(r"\b[1-9]\d{10}\b"),
        "description": "Turk Kimlik Numarasi",
        "severity": 0.7,
        "category": "PII",
    },
    "IBAN": {
        "regex": re.compile(r"\bTR\d{2}[0-9]{22}\b"),
        "description": "Turk IBAN Numarasi",
        "severity": 0.8,
        "category": "FINANCIAL",
    },
    "CREDIT_CARD": {
        # Visa, MasterCard, Amex, Discover - 13-19 hane
        "regex": re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
        "description": "Kredi Karti Numarasi",
        "severity": 0.9,
        "category": "FINANCIAL",
        "validator": "luhn",  # Luhn algoritmasi ile dogrulama
    },
    "EMAIL": {
        "regex": re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"),
        "description": "E-posta Adresi",
        "severity": 0.4,
        "category": "PII",
    },
    "PHONE_TR": {
        # +90 5XX XXX XX XX, 05XX XXX XX XX, 5XX XXX XX XX
        "regex": re.compile(r"(?:\+90|0)?\s*5\d{2}\s*\d{3}\s*\d{2}\s*\d{2}"),
        "description": "Turkiye Telefon Numarasi",
        "severity": 0.5,
        "category": "PII",
    },
    "PASSPORT_TR": {
        # TC Pasaport: harf + 8 rakam (ornek: U12345678)
        "regex": re.compile(r"\b[A-Z]\d{8}\b"),
        "description": "Turkiye Pasaport Numarasi",
        "severity": 0.8,
        "category": "PII",
    },
    "IP_ADDRESS": {
        "regex": re.compile(
            r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
        ),
        "description": "IPv4 Adresi",
        "severity": 0.3,
        "category": "NETWORK",
    },
    "API_KEY": {
        # Generic: api_key, apikey, token, secret -> "xxx" veya xxx
        "regex": re.compile(
            r"(?i)(?:api[_-]?key|apikey|secret|token|access[_-]?key)[\s:=\"']+([A-Za-z0-9_\-]{20,})",
        ),
        "description": "API Anahtari / Token",
        "severity": 0.85,
        "category": "CREDENTIAL",
    },
    "AWS_KEY": {
        # AKIA + 16 karakter
        "regex": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "description": "AWS Access Key",
        "severity": 0.95,
        "category": "CREDENTIAL",
    },
    "PRIVATE_KEY": {
        "regex": re.compile(
            r"-----BEGIN (?:RSA |DSA |EC |OPENSSH |PGP )?PRIVATE KEY-----"
        ),
        "description": "Ozel Anahtar (SSH/SSL/PGP)",
        "severity": 1.0,
        "category": "CREDENTIAL",
    },
    "JWT_TOKEN": {
        # Base64 header.payload.signature
        "regex": re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
        "description": "JWT Token",
        "severity": 0.8,
        "category": "CREDENTIAL",
    },
}

RISK_THRESHOLDS = {
    "LOW": (0.0, 0.3),
    "MEDIUM": (0.3, 0.6),
    "HIGH": (0.6, 0.8),
    "CRITICAL": (0.8, 1.0),
}


# ============================================================
# VALIDATORS (Yanlis pozitifleri azaltmak icin)
# ============================================================

def luhn_check(number: str) -> bool:
    """
    Luhn algoritmasi ile kredi karti numarasi dogrulama.
    Sadece regex ile yakalanan degil, gercekten gecerli olanlari filtrele.
    """
    digits = [int(d) for d in re.sub(r"[^\d]", "", number)]
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    for i, digit in enumerate(reversed(digits)):
        if i % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def tc_kimlik_check(number: str) -> bool:
    """
    TC Kimlik dogrulama algoritmasi.
    Ilk 10 hanenin belirli toplami son hane ile eslesmeli.
    """
    if len(number) != 11 or not number.isdigit():
        return False
    if number[0] == "0":
        return False
    digits = [int(d) for d in number]
    odd_sum = sum(digits[i] for i in range(0, 9, 2))
    even_sum = sum(digits[i] for i in range(1, 8, 2))
    digit10 = (odd_sum * 7 - even_sum) % 10
    digit11 = sum(digits[:10]) % 10
    return digits[9] == digit10 and digits[10] == digit11


VALIDATORS = {
    "luhn": luhn_check,
    "tc_kimlik": tc_kimlik_check,
}


# ============================================================
# MASKELEME
# ============================================================

def mask_value(value: str, data_type: str) -> str:
    """Hassas veriyi kismen gizle."""
    cleaned = re.sub(r"[\s\-]", "", value)
    
    if data_type == "TC_KIMLIK" and len(cleaned) >= 7:
        return f"{cleaned[:3]}****{cleaned[-3:]}"
    elif data_type == "IBAN" and len(cleaned) >= 8:
        return f"{cleaned[:4]}****{cleaned[-4:]}"
    elif data_type == "CREDIT_CARD" and len(cleaned) >= 8:
        return f"{cleaned[:4]}****{cleaned[-4:]}"
    elif data_type == "EMAIL":
        parts = value.split("@")
        if len(parts) == 2 and len(parts[0]) > 2:
            return f"{parts[0][:2]}***@{parts[1]}"
        return "***@***"
    elif data_type == "PHONE_TR" and len(cleaned) >= 8:
        return f"{cleaned[:4]}***{cleaned[-2:]}"
    elif data_type == "PASSPORT_TR" and len(value) >= 5:
        return f"{value[:2]}****{value[-2:]}"
    elif data_type == "IP_ADDRESS":
        parts = value.split(".")
        if len(parts) == 4:
            return f"{parts[0]}.{parts[1]}.***.***"
        return "***.***.***.***"
    elif data_type in ("API_KEY", "AWS_KEY", "JWT_TOKEN"):
        if len(value) > 8:
            return f"{value[:4]}****{value[-4:]}"
        return "****"
    elif data_type == "PRIVATE_KEY":
        return "[PRIVATE_KEY_REDACTED]"
    
    return "****"


# ============================================================
# TESPIT
# ============================================================

def detect_sensitive_data(content: str) -> List[Detection]:
    """Icerikte tum hassas veri turlerini tara."""
    detections = []
    seen_positions = set()  # Ayni konumu tekrar raporlama

    for data_type, pattern_info in PATTERNS.items():
        matches = pattern_info["regex"].finditer(content)
        for match in matches:
            # API_KEY icin grup 1, digerleri icin tum eslesme
            if data_type == "API_KEY":
                value = match.group(1) if match.groups() else match.group(0)
                position = match.start(1) if match.groups() else match.start()
            else:
                value = match.group(0)
                position = match.start()

            # Validator varsa uygula
            validator_name = pattern_info.get("validator")
            if validator_name and validator_name in VALIDATORS:
                if not VALIDATORS[validator_name](value):
                    continue  # Gecersiz, atla

            # Ayni konumda baska tur eslesmesi varsa atla (cakisma)
            position_key = (position, len(value))
            if position_key in seen_positions:
                continue
            seen_positions.add(position_key)

            masked = mask_value(value, data_type)
            detection = Detection(
                data_type=data_type,
                value=masked,
                position=position,
            )
            detections.append(detection)
            logger.info(
                f"[TESPIT] {data_type} ({pattern_info['category']}): "
                f"{masked} (pozisyon: {position})"
            )

    return detections


# ============================================================
# RISK HESAPLAMA
# ============================================================

def calculate_risk_score(detections: List[Detection]) -> float:
    """
    Risk puani:
    - Temel: en yuksek severity
    - Coklu tespit carpani: +%10 her ek tespit
    - Kategori cesitliligi bonusu: +0.15 birden fazla kategori
    - Kimlik bilgisi (credential) varligi: minimum 0.8 garantisi
    """
    if not detections:
        return 0.0

    severities = [PATTERNS[d.data_type]["severity"] for d in detections if d.data_type in PATTERNS]
    if not severities:
        return 0.0

    base_score = max(severities)
    count_multiplier = 1.0 + (len(detections) - 1) * 0.1

    categories = set(PATTERNS[d.data_type]["category"] for d in detections if d.data_type in PATTERNS)
    diversity_bonus = 0.15 if len(categories) > 1 else 0.0

    # Credential bulunursa minimum 0.8
    credential_floor = 0.8 if "CREDENTIAL" in categories else 0.0

    score = max(
        base_score * count_multiplier + diversity_bonus,
        credential_floor,
    )
    return round(min(score, 1.0), 2)


def determine_risk_level(risk_score: float) -> str:
    for level, (low, high) in RISK_THRESHOLDS.items():
        if low <= risk_score < high:
            return level
    return "CRITICAL"


def determine_action(risk_score: float) -> str:
    if risk_score < 0.3:
        return "allow"
    elif risk_score < 0.6:
        return "alert"
    else:
        return "block"


def classify_content(content: str) -> Tuple[List[Detection], float, str, str]:
    """Ana siniflandirma fonksiyonu."""
    detections = detect_sensitive_data(content)
    risk_score = calculate_risk_score(detections)
    risk_level = determine_risk_level(risk_score)
    action = determine_action(risk_score)

    categories = set(PATTERNS[d.data_type]["category"] for d in detections if d.data_type in PATTERNS)
    logger.info(
        f"[SINIFLANDIRMA] Tespit: {len(detections)}, "
        f"Kategoriler: {categories}, "
        f"Risk: {risk_score} ({risk_level}), Aksiyon: {action}"
    )

    return detections, risk_score, risk_level, action
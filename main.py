"""FastAPI service for the latest BMKG earthquake bulletin."""
from __future__ import annotations

import logging
import os
import xml.etree.ElementTree as ET

import requests
import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Literal

LOGGER = logging.getLogger(__name__)
BMKG_URL = "https://data.bmkg.go.id/DataMKG/TEWS/autogempa.xml"
BMKG_TIMEOUT_SECONDS = float(os.getenv("BMKG_TIMEOUT_SECONDS", "8"))

class HealthResponse(BaseModel):
    status: Literal["Online"]
    system: str
    message: str


class GempaData(BaseModel):
    tanggal: str
    jam: str
    koordinat: str
    magnitude: str
    kedalaman: str
    wilayah: str
    potensi_tsunami: str
    dirasakan: str


class GempaResponse(BaseModel):
    status: Literal["success"]
    source: Literal["BMKG Indonesia"]
    data: GempaData


app = FastAPI(
    title="Enviro AI Dashboard API",
    description="Backend service for environmental data and BMKG earthquake bulletins.",
    version="1.2.0",
)


def parse_gempa_xml(xml_content: bytes) -> dict:
    """Convert the BMKG XML bulletin into a stable JSON-compatible object."""
    try:
        root = ET.fromstring(xml_content)
    except ET.ParseError as exc:
        raise ValueError("BMKG returned malformed XML") from exc

    gempa = root.find("gempa")
    if gempa is None:
        raise ValueError("BMKG XML does not contain a gempa element")

    def safe_get(tag_path: str) -> str:
        element = gempa.find(tag_path)
        if element is None or element.text is None:
            return "Data tidak tersedia"
        value = element.text.strip()
        return value or "Data tidak tersedia"

    return {
        "tanggal": safe_get("Tanggal"),
        "jam": safe_get("Jam"),
        "koordinat": safe_get("point/coordinates"),
        "magnitude": safe_get("Magnitude"),
        "kedalaman": safe_get("Kedalaman"),
        "wilayah": safe_get("Wilayah"),
        "potensi_tsunami": safe_get("Potensi"),
        "dirasakan": safe_get("Dirasakan"),
    }


@app.get("/", response_model=HealthResponse)
def health_check():
    return {
        "status": "Online",
        "system": "Enviro AI Backend",
        "message": "API service is ready.",
    }


@app.get("/api/v1/gempa-realtime", response_model=GempaResponse)
def get_gempa_realtime():
    try:
        response = requests.get(BMKG_URL, timeout=BMKG_TIMEOUT_SECONDS)
        response.raise_for_status()
    except requests.Timeout as exc:
        LOGGER.warning("BMKG request timed out")
        raise HTTPException(
            status_code=504,
            detail="BMKG data source did not respond before the request timeout.",
        ) from exc
    except requests.RequestException as exc:
        LOGGER.warning("BMKG request failed: %s", exc.__class__.__name__)
        raise HTTPException(
            status_code=502,
            detail="BMKG data source is currently unavailable.",
        ) from exc

    try:
        earthquake = parse_gempa_xml(response.content)
    except ValueError as exc:
        LOGGER.warning("BMKG returned an invalid earthquake bulletin")
        raise HTTPException(
            status_code=502,
            detail="BMKG returned an invalid earthquake bulletin.",
        ) from exc

    return {
        "status": "success",
        "source": "BMKG Indonesia",
        "data": earthquake,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(
        "main:app",
        host=os.getenv("API_HOST", "127.0.0.1"),
        port=int(os.getenv("API_PORT", "8000")),
        reload=os.getenv("API_RELOAD", "0") == "1",
    )

"""
label_core.py — EASY WAY · Lógica de etiquetas
=============================================
BIN eliminado del QR y de la lógica.
QR payload: Part,Quantity,Fecha
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import base64
import io
import socket

import pandas as pd
import qrcode


DEFAULT_PART = "F01144"


@dataclass(frozen=True)
class LabelData:
    part_number:    str
    quantity_yards: str

    @property
    def qr_payload(self) -> str:
        fecha = datetime.now().strftime("%d/%m/%Y")
        return f"{self.part_number},{self.quantity_yards},{fecha}"


def clean_text(value: object, max_length: int = 80) -> str:
    text = "" if value is None else str(value).strip()
    text = text.replace("^", "").replace("~", "")
    return text[:max_length]


def normalize_quantity(value: object) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    number = pd.to_numeric(value, errors="coerce")
    if pd.notna(number):
        if float(number).is_integer():
            return str(int(number))
        return f"{float(number):.2f}".rstrip("0").rstrip(".")
    return clean_text(value, 30)


def build_label(part_number: object, quantity_yards: object) -> LabelData:
    return LabelData(
        part_number=clean_text(part_number or DEFAULT_PART, 80),
        quantity_yards=normalize_quantity(quantity_yards),
    )


def validate_label(label: LabelData) -> list[str]:
    errors: list[str] = []
    if not label.part_number:
        errors.append("Número de parte requerido.")
    if not label.quantity_yards:
        errors.append("Cantidad en yardas requerida.")
    return errors


def make_zpl(label: LabelData, copies: int = 1) -> str:
    created_at  = datetime.now().strftime("%d/%m/%Y %H:%M")
    part_number = clean_text(label.part_number, 80)
    quantity    = clean_text(label.quantity_yards, 30)
    qr_payload  = clean_text(label.qr_payload, 500)
    safe_copies = max(1, min(int(copies), 99))

    return "\n".join([
        "^XA",
        "^CI28",
        "^MMT",
        "^PW609",
        "^LL102",
        "^LS0",
        "^FO8,6^GB593,90,1^FS",
        f"^FO18,14^A0N,26,26^FDPART: {part_number}^FS",
        f"^FO18,50^A0N,22,22^FDQTY: {quantity} YD^FS",
        f"^FO18,76^A0N,14,14^FD{created_at}^FS",
        "^FO488,12^BQN,2,3^FDLA," + qr_payload + "^FS",
        f"^PQ{safe_copies},0,1,Y",
        "^XZ",
    ])


def make_qr_data_uri(payload: str) -> str:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    image = qr.make_image(fill_color="#111827", back_color="#ffffff").convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def labels_from_dataframe(
    df: pd.DataFrame,
    part_column: str,
    quantity_column: str,
) -> list[LabelData]:
    labels: list[LabelData] = []
    for _, row in df.iterrows():
        label = build_label(row[part_column], row[quantity_column])
        if not validate_label(label):
            labels.append(label)
    return labels


def read_inventory_file(uploaded_file) -> pd.DataFrame:
    if uploaded_file.name.lower().endswith(".csv"):
        raw = uploaded_file.read()
        uploaded_file.seek(0)
        sample = raw[:2048].decode("utf-8", errors="replace")
        sep = ";" if sample.count(";") > sample.count(",") else ","
        df = pd.read_csv(uploaded_file, sep=sep)
    else:
        df = pd.read_excel(uploaded_file)
    df.columns = df.columns.astype(str).str.strip()
    df.dropna(how="all", inplace=True)
    df.reset_index(drop=True, inplace=True)
    return df


def guess_column(columns: list[str], candidates: list[str]) -> int:
    lower_map = {c.lower().strip(): i for i, c in enumerate(columns)}
    for candidate in candidates:
        idx = lower_map.get(candidate.lower())
        if idx is not None:
            return idx
    return 0


def send_to_printer(zpl: str, ip: str, port: int, timeout: int = 5) -> None:
    with socket.create_connection((ip.strip(), int(port)), timeout=timeout) as sock:
        sock.sendall(zpl.encode("utf-8"))

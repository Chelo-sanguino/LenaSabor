import io
import logging
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from minio import Minio
from minio.error import S3Error
from weasyprint import HTML

from app.core.config import settings

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
_jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)


def ticket_object_key(branch_id: int, order_id: int) -> str:
    """Construye la ruta estándar en MinIO para el ticket PDF."""
    return f"tickets/{branch_id}/{order_id}.pdf"


def render_ticket_pdf(snapshot: dict[str, Any]) -> bytes:
    """Genera los bytes de un ticket PDF de 80mm desde un snapshot inmutable."""
    template = _jinja_env.get_template("ticket.html")
    item_count = len(snapshot.get("items", []))
    page_height_mm = max(110, 85 + item_count * 7)
    html_str = template.render(snapshot=snapshot, page_height_mm=page_height_mm)
    pdf_bytes = HTML(string=html_str).write_pdf()
    return bytes(pdf_bytes)


def _minio_client() -> Minio:
    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_root_user,
        secret_key=settings.minio_root_password,
        secure=settings.minio_use_ssl,
    )


def upload_ticket_pdf(object_key: str, pdf_bytes: bytes) -> None:
    """Sube el PDF generado a MinIO creando el bucket si aún no existe."""
    client = _minio_client()
    if not client.bucket_exists(settings.minio_bucket):
        client.make_bucket(settings.minio_bucket)
    client.put_object(
        settings.minio_bucket,
        object_key,
        io.BytesIO(pdf_bytes),
        length=len(pdf_bytes),
        content_type="application/pdf",
    )


def download_ticket_pdf(object_key: str) -> bytes | None:
    """Descarga el PDF desde MinIO si existe; devuelve None si no se encuentra."""
    client = _minio_client()
    try:
        response = client.get_object(settings.minio_bucket, object_key)
        try:
            return bytes(response.read())
        finally:
            response.close()
            response.release_conn()
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchBucket"}:
            return None
        logger.warning("Error consultando MinIO para %s: %s", object_key, exc)
        return None

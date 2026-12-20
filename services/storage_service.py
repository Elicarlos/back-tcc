"""Guarda a foto da redação entregue num bucket S3 (ou compatível, ex.: MinIO).

Sem isso configurado, a entrega continua funcionando normalmente, só sem foto: quem chama
trata None/exceção como "sem foto" e segue em frente, nunca derruba a entrega por causa disto.
"""
import uuid
from typing import Optional

import boto3
from botocore.config import Config as BotoConfig

from core.config import settings


def _cliente():
    return boto3.client(
        "s3",
        endpoint_url=settings.S3_ENDPOINT,
        aws_access_key_id=settings.S3_ACCESS_KEY,
        aws_secret_access_key=settings.S3_SECRET_KEY,
        region_name=settings.S3_REGION,
        config=BotoConfig(signature_version="s3v4"),
    )


def salvar_foto_redacao(dados: bytes, content_type: str, student_id: int) -> Optional[str]:
    """Envia a foto pro bucket e devolve a URL pública, ou None se o S3 não estiver configurado."""
    if not settings.S3_DISPONIVEL:
        return None

    extensao = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}.get(content_type, "jpg")
    chave = f"{settings.S3_PREFIX}/{student_id}/{uuid.uuid4().hex}.{extensao}"

    _cliente().put_object(
        Bucket=settings.S3_BUCKET_NAME,
        Key=chave,
        Body=dados,
        ContentType=content_type,
    )
    return f"{settings.S3_ENDPOINT}/{settings.S3_BUCKET_NAME}/{chave}"

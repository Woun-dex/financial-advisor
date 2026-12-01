from minio import Minio
from minio.error import S3Error
from config import get_settings
from io import BytesIO
from uuid import uuid4
import logging

logger = logging.getLogger(__name__)

settings = get_settings()


def get_minio_client() -> Minio:
    client = Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )
    return client


def ensure_bucket_exists():
    client = get_minio_client()
    try:
        if not client.bucket_exists(settings.minio_bucket):
            client.make_bucket(settings.minio_bucket)
            logger.info(f"Created bucket: {settings.minio_bucket}")
    except S3Error as e:
        logger.error(f"Error creating bucket: {e}")
        raise


def upload_file(file_name: str, file_data: BytesIO, content_type: str, organization_id: str):
    client = get_minio_client()
    try:
        file_data.seek(0)
        object_name = f"{organization_id}/{uuid4().hex}/{file_name}"
        file_size = len(file_data.getvalue())

        client.put_object(
            settings.minio_bucket,
            object_name,
            file_data,
            file_size,
            content_type=content_type,
        )
        logger.info(f"Uploaded file: {object_name}")
        return object_name
    except S3Error as e:
        logger.error(f"Error uploading file: {e}")
        raise


def download_file(object_name: str) -> BytesIO:
    client = get_minio_client()
    try:
        response = client.get_object(settings.minio_bucket, object_name)
        file_data = BytesIO(response.read())
        response.close()
        return file_data
    except S3Error as e:
        logger.error(f"Error downloading file: {e}")
        raise


def delete_file(object_name: str):
    client = get_minio_client()
    try:
        client.remove_object(settings.minio_bucket, object_name)
        logger.info(f"Deleted file: {object_name}")
    except S3Error as e:
        logger.error(f"Error deleting file: {e}")
        raise


def list_files(organization_id: str):
    client = get_minio_client()
    try:
        objects = client.list_objects(
            settings.minio_bucket,
            prefix=f"{organization_id}/",
            recursive=True,
        )
        return list(objects)
    except S3Error as e:
        logger.error(f"Error listing files: {e}")
        raise

"""Server-only Storage access. Object names never come from a user's filename."""

from pathlib import Path, PurePosixPath
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from ..config import settings


class MediaStorage:
    def __init__(self, config=settings, transport=None):
        self.config = config
        self.transport = transport

    @staticmethod
    def object_key(key: str) -> str:
        parts = PurePosixPath(key).parts
        if (
            len(parts) != 2
            or parts[0] not in ("avatars", "presentations")
            or ".." in parts
            or "\\" in key
            or key.startswith("/")
        ):
            raise ValueError("Invalid media object key")
        return "/".join(parts)

    def public_url(self, key: str) -> str:
        key = self.object_key(key)
        if not self.config.supabase_url:
            raise HTTPException(503, "storage_not_configured")
        return f"{self.config.supabase_url}/storage/v1/object/public/{quote(self.config.supabase_storage_bucket, safe='')}/{quote(key, safe='/')}"

    def ensure_configured(self) -> str:
        secret = (
            self.config.supabase_secret_key.get_secret_value()
            or self.config.supabase_service_role_key.get_secret_value()
        )
        if self.config.storage_backend != "local" and (
            not self.config.supabase_url or not secret
        ):
            raise HTTPException(503, "storage_not_configured")
        return secret

    async def save(
        self, key: str, data: bytes, content_type: str, *, upsert=False
    ) -> str:
        key = self.object_key(key)
        if self.config.storage_backend == "local":
            path = Path(self.config.upload_dir) / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return "/media/" + key if key.startswith("avatars/") else str(path)
        secret = self.ensure_configured()
        headers = {
            "apikey": secret,
            "Content-Type": content_type,
            "x-upsert": "true" if upsert else "false",
            "cache-control": "max-age=3600",
        }
        # New sb_secret_ keys belong in apikey, not in a JWT bearer header.
        if not secret.startswith("sb_secret_"):
            headers["Authorization"] = "Bearer " + secret
        url = f"{self.config.supabase_url}/storage/v1/object/{quote(self.config.supabase_storage_bucket, safe='')}/{quote(key, safe='/')}"
        try:
            async with httpx.AsyncClient(
                timeout=60, transport=self.transport
            ) as client:
                response = await client.post(url, headers=headers, content=data)
                response.raise_for_status()
        except httpx.HTTPError:
            # Never expose upstream bodies, request headers or credentials.
            raise HTTPException(502, "storage_unavailable") from None
        return self.public_url(key)


media_storage = MediaStorage()

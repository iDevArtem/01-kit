import asyncio
from contextlib import closing

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from zeroone_delivery.core.config import S3Options

from . import ObjectRef, checked_key


class S3Storage:
    def __init__(self, cfg: S3Options):
        if not cfg.s3_access_key_id or not cfg.s3_secret_access_key:
            raise ValueError("Не заданы credentials S3")
        self.bucket = cfg.s3_bucket
        self.prefix = cfg.s3_prefix
        self.target = cfg.target
        self.client = boto3.Session().client(
            "s3",
            endpoint_url=cfg.s3_endpoint,
            region_name=cfg.s3_region,
            aws_access_key_id=cfg.s3_access_key_id.get_secret_value(),
            aws_secret_access_key=cfg.s3_secret_access_key.get_secret_value(),
            config=Config(
                connect_timeout=cfg.dependency_timeout_seconds,
                read_timeout=cfg.dependency_timeout_seconds,
                retries={"total_max_attempts": 1},
                s3={"addressing_style": "path"},
                signature_version="s3v4",
            ),
        )

    async def check(self) -> None:
        await asyncio.to_thread(self.client.head_bucket, Bucket=self.bucket)

    async def empty(self) -> bool:
        result = await asyncio.to_thread(
            self.client.list_objects_v2, Bucket=self.bucket, Prefix=f"{self.prefix}/", MaxKeys=1
        )
        return (
            result.get("KeyCount") == 0 and not result.get("Contents") and not result.get("IsTruncated")
        )

    async def put(self, data: bytes, *, owner_id: str, mime: str) -> ObjectRef:
        ref = ObjectRef.describe(data, owner_id, mime)
        await self.put_version(ref, data)
        return ref

    async def put_version(self, ref: ObjectRef, data: bytes) -> None:
        ref.verify(data)
        try:
            await asyncio.to_thread(
                self.client.put_object,
                Bucket=self.bucket,
                Key=f"{self.prefix}/{ref.object_key}",
                Body=data,
                ContentType=ref.mime,
                IfNoneMatch="*",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] in (
                "PreconditionFailed",
                "ConditionalRequestConflict",
            ):
                raise FileExistsError from None
            raise

    async def get(self, ref: ObjectRef) -> bytes:
        def read() -> bytes:
            try:
                response = self.client.get_object(
                    Bucket=self.bucket, Key=f"{self.prefix}/{ref.object_key}"
                )
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "NoSuchKey":
                    raise FileNotFoundError from None
                raise
            with closing(response["Body"]) as stream:
                if response.get("ContentType", ref.mime) != ref.mime:
                    raise ValueError("Unexpected object type")
                return ref.verify(stream.read(ref.size + 1))

        return await asyncio.to_thread(read)

    async def delete(self, ref: ObjectRef) -> None:
        def remove() -> None:
            key = f"{self.prefix}/{ref.object_key}"
            try:
                response = self.client.get_object(Bucket=self.bucket, Key=key)
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "NoSuchKey":
                    return
                raise
            with closing(response["Body"]) as stream:
                ref.verify(stream.read(ref.size + 1))
            version = response.get("VersionId")
            if version:
                self.client.delete_object(
                    Bucket=self.bucket, Key=key, IfMatch=response["ETag"], VersionId=version
                )
            else:
                self.client.delete_object(Bucket=self.bucket, Key=key, IfMatch=response["ETag"])

        await asyncio.to_thread(remove)

    def direct(self, ref: ObjectRef, seconds: int):
        return self.client.generate_presigned_post(
            self.bucket,
            f"{self.prefix}/{ref.object_key}",
            Fields={"Content-Type": ref.mime},
            Conditions=[{"Content-Type": ref.mime}, ["content-length-range", ref.size, ref.size]],
            ExpiresIn=seconds,
        )

    async def discard(self, key: str) -> None:
        # Only random staging keys and unpublished promotion keys reach this path.
        def remove():
            params = {"Bucket": self.bucket, "Key": f"{self.prefix}/{checked_key(key)}"}
            for _ in range(32):
                try:
                    current = self.client.head_object(**params)
                except ClientError as exc:
                    if exc.response["Error"]["Code"] in ("404", "NotFound", "NoSuchKey"):
                        return
                    raise
                version = current.get("VersionId")
                match = {"IfMatch": current["ETag"]}
                if version:
                    match["VersionId"] = version
                self.client.delete_object(**params, **match)
                if not version:
                    return
            raise OSError("More temporary versions remain")

        await asyncio.to_thread(remove)

    async def close(self) -> None:
        await asyncio.to_thread(self.client.close)

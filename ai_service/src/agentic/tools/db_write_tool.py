# ai_service/src/agentic/tools/db_write_tool.py
from __future__ import annotations
import asyncio
import hashlib
import json
import shutil
import uuid
from datetime import datetime, timezone
from typing import Any
from langchain_core.tools import tool

from ..config import AppConfig
from ..logger import logging
from ..models.common import AgenticBaseModel, OperationResult, OperationStatus

class DBWriteInput(AgenticBaseModel):
    category: str
    data: dict[str, Any]

def _calculate_checksum(data: dict[str, Any]) -> str:
    content = json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",", ":"))
    return hashlib.sha256(content.encode("utf-8")).hexdigest()

def create_db_write_tool(config: AppConfig):
    """
    Create the human-review queue tool for proposed knowledge updates.

    The factory binds application storage configuration to a LangChain tool
    that safely stages structured knowledge records for human review instead
    of directly modifying the production knowledge base.
    """

    def _write_sync(category: str,data: dict[str, Any]) -> OperationResult:
        file_path = config.storage.pending_review_file

        file_path.parent.mkdir(parents=True,exist_ok=True)

        if file_path.exists() and not file_path.is_file():
            return OperationResult(
                status=OperationStatus.FAILED,
                message="Review queue path is not a regular file.",
                error=f"Invalid review queue path: {file_path}",
            )

        current_data: dict[str, Any] = {}

        if file_path.exists():
            try:
                with file_path.open("r",encoding="utf-8") as handle:
                    loaded = json.load(handle)
                    if isinstance(loaded, dict):
                        current_data = loaded
            except json.JSONDecodeError as exc:
                logging.warning(
                    "⚠️ Review queue contains malformed JSON; "
                    "starting with an empty queue: %s",
                    exc,
                )

            except OSError as exc:
                logging.error(
                    "❌ Could not read review queue: %s",
                    exc,
                )
                return OperationResult(
                    status=OperationStatus.FAILED,
                    message="Could not read review queue.",
                    error=str(exc),
                )

        queue = current_data.setdefault(category,[],)

        if not isinstance(queue, list):
            queue = []
            current_data[category] = queue

        checksum = _calculate_checksum(data)

        enriched = dict(data)
        enriched.update(
            {
                "meta_id": (f"pending_{uuid.uuid4().hex[:12]}"),
                "meta_status": "PENDING_HUMAN_REVIEW",
                "meta_created_at": datetime.now(timezone.utc).isoformat(),
                "meta_source_agent": "GoCare_Agent_v1",
                "meta_checksum": checksum,
            }
        )

        queue.append(enriched)
        temp_file = file_path.with_suffix(file_path.suffix + ".tmp")

        try:
            with temp_file.open("w",encoding="utf-8") as handle:
                json.dump(current_data,handle,indent=2,ensure_ascii=False)

            shutil.move(str(temp_file),str(file_path))

        finally:
            if temp_file.exists():temp_file.unlink(missing_ok=True)

        return OperationResult(
            status=OperationStatus.SUCCESS,
            message=(
                f"Queued {category} data for human review."
            ),
            data={
                "meta_id": enriched["meta_id"],
                "checksum": checksum,
                "file": str(file_path),
            },
        )

    @tool(
        "db_write",
        args_schema=DBWriteInput,
    )
    async def db_write(category: str,data: dict[str, Any],) -> OperationResult:
        """
        Queue structured knowledge data for human review.

        The tool writes a pending-review record to the configured local review
        queue instead of directly modifying the production knowledge database.
        Each record receives a unique metadata ID, timestamp, source-agent
        marker, and deterministic checksum.

        It does not approve, publish, overwrite, or directly mutate production
        knowledge.

        Args:
            category: Knowledge category under which the pending record should
                be queued.
            data: Structured knowledge data proposed for human or curator review.

        Returns:
            An OperationResult containing the pending review ID, checksum,
            queue location, and operation status.

        Important:
            Data written by this tool remains pending until an external review
            or curation process accepts it.
        """
        try:
            return await asyncio.to_thread(_write_sync,category,data)

        except Exception as exc:
            logging.error(
                "❌ Review queue write failed: %s",
                exc,
                exc_info=True,
            )

            return OperationResult(
                status=OperationStatus.FAILED,
                message="Review queue write failed.",
                error=str(exc),
            )

    return db_write

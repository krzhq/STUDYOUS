"""Fail-closed token pricing and durable, concurrent-safe per-document budgets."""

import hashlib
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_CEILING, Decimal
from functools import lru_cache

import tiktoken
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..config import settings
from ..models import AiDocumentBudget, now, uid

# Official OpenAI standard prices verified 2026-12-03; USD per million tokens.
# https://developers.openai.com/api/docs/models/gpt-4.1-mini
# Unknown models/providers are rejected, never assigned an assumed cheap rate.
PRICES = {
    "gpt-4.1-mini": (Decimal("0.40"), Decimal("1.60")),
    "gpt-4.1-mini-2025-04-14": (Decimal("0.40"), Decimal("1.60")),
}


def token_cost(prompt_tokens, completion_tokens):
    input_rate, output_rate = PRICES[settings.ai_model]
    # One USD/million tokens equals one micro-USD/token; round up once.
    return int(
        (
            prompt_tokens * input_rate + completion_tokens * output_rate
        ).to_integral_value(rounding=ROUND_CEILING)
    )


def validate_pricing():
    if (
        settings.ai_model not in PRICES
        or settings.ai_base_url.rstrip("/") != "https://api.openai.com/v1"
    ):
        raise HTTPException(503, "ai_budget_model_unsupported")


@lru_cache(maxsize=1)
def encoding():
    return tiktoken.get_encoding("o200k_base")


def request_budget(payload):
    validate_pricing()
    # Include role/framing overhead and reserve additional input tokens for
    # protocol overhead. All text is counted, including the validation schema.
    tokens = sum(
        len(encoding().encode(m["content"], disallowed_special=())) + 16
        for m in payload["messages"]
    )
    input_bound = math.ceil(tokens * 1.05) + 512
    maximum = token_cost(input_bound, payload["max_completion_tokens"])
    reservation = math.ceil(maximum * 1.05)
    if reservation > budget_limit():
        raise HTTPException(422, "ai_document_budget_exceeded")
    return reservation


def budget_limit():
    return int(min(settings.ai_file_budget_usd, Decimal("0.03")) * 1_000_000)


@dataclass(frozen=True)
class Reservation:
    document_id: str
    key: str
    signature: str
    amount: int


def reserve(db, user_id, content, signature, amount):
    normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", content)).strip()
    document_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    signature = hashlib.sha256(
        json.dumps(signature, sort_keys=True).encode()
    ).hexdigest()
    db.execute(
        insert(AiDocumentBudget)
        .values(
            id=uid(),
            user_id=user_id,
            document_hash=document_hash,
            spent_microusd=0,
            results={},
            last_usage={},
        )
        .on_conflict_do_nothing(index_elements=["user_id", "document_hash"])
    )
    row = db.scalar(
        select(AiDocumentBudget)
        .where(
            AiDocumentBudget.user_id == user_id,
            AiDocumentBudget.document_hash == document_hash,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    cached = row.results.get(signature)
    if cached:
        db.commit()
        return None, cached
    if row.pending_key and row.pending_since > now() - timedelta(minutes=5):
        db.rollback()
        raise HTTPException(409, "ai_generation_in_progress")
    # A crashed/timed-out call may have been billed. Its reserved amount is
    # retained even after restart; never refund an unknown provider charge.
    if row.spent_microusd + amount > budget_limit():
        db.rollback()
        raise HTTPException(422, "ai_document_budget_exhausted")
    row.spent_microusd += amount
    row.pending_key, row.pending_since = uid(), now()
    reservation = Reservation(row.id, row.pending_key, signature, amount)
    db.commit()  # Commit BEFORE contacting the paid API.
    return reservation, None


def settle(db, reservation, charged, usage, result=None):
    row = db.scalar(
        select(AiDocumentBudget)
        .where(
            AiDocumentBudget.id == reservation.document_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row.pending_key != reservation.key:
        db.rollback()
        return  # An old, abandoned request cannot refund a newer reservation.
    if charged is not None:
        row.spent_microusd += charged - reservation.amount
    row.last_usage = {
        **usage,
        "charged_microusd": charged,
        "reserved_microusd": reservation.amount,
        "model": settings.ai_model,
        "status": "complete" if result else "failed",
    }
    if result:
        row.results = {**row.results, reservation.signature: result}
    row.pending_key = row.pending_since = None
    db.commit()

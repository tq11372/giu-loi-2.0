"""Tenant-scoped, versioned storage of validated policy translations."""

import hashlib
import json
import threading
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import CompiledPolicyCacheRecord, DatabaseManager
from app.llm.compiler import VietnamesePromoCompiler
from app.schema.promo_ir import CampaignSpec, normalize_nfc


class PersistentPromoCompiler(VietnamesePromoCompiler):
    def __init__(self, compiler: VietnamesePromoCompiler, database: DatabaseManager) -> None:
        super().__init__(compiler.llm_client)
        self.compiler = compiler
        self.database = database
        version = hashlib.sha256(
            json.dumps(CampaignSpec.model_json_schema(), sort_keys=True).encode()
        )
        for name in ("compiler.py", "segmenter.py"):
            version.update(Path(__file__).with_name(name).read_bytes())
        self.version = version.hexdigest()
        self.locks = [threading.Lock() for _ in range(64)]

    def compile(
        self, raw_text: str, campaign_id: str = "compiled-vi", prefer_llm: bool = True
    ) -> tuple[CampaignSpec, str]:
        if not prefer_llm:
            return self.compiler.compile(raw_text, campaign_id, False)
        scope = self.llm_client.current_request
        tenant = scope.tenant_id if scope else "default"
        text = normalize_nfc(raw_text.strip())
        key = hashlib.sha256(
            json.dumps([self.version, tenant, text], ensure_ascii=False).encode()
        ).hexdigest()
        # Coalesce identical new requests within this worker. Across processes the
        # primary key keeps the committed response consistent if two fills race.
        with self.locks[int(key[:2], 16) % len(self.locks)]:
            with Session(self.database.engine) as db:
                record = db.get(CompiledPolicyCacheRecord, key)
                if record:
                    try:
                        spec = CampaignSpec.model_validate_json(record.payload_json)
                    except ValidationError:
                        db.delete(record)
                        db.commit()
                    else:
                        return spec.model_copy(
                            update={"campaign_id": campaign_id}
                        ), f"db-cache:{record.provider}"

            spec, engine = self.compiler.compile(text, campaign_id, True)
            if spec.compilation_degraded or engine.startswith("deterministic"):
                return spec, engine
            provider = engine.removeprefix("cache:")
            payload = CampaignSpec.model_validate_json(spec.model_dump_json()).model_dump_json()
            with Session(self.database.engine) as db:
                db.add(
                    CompiledPolicyCacheRecord(
                        cache_key=key, provider=provider, payload_json=payload
                    )
                )
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
                    winner = db.get(CompiledPolicyCacheRecord, key)
                    if winner is None:
                        raise
                    winning_spec = CampaignSpec.model_validate_json(winner.payload_json)
                    return winning_spec.model_copy(
                        update={"campaign_id": campaign_id}
                    ), f"db-cache:{winner.provider}"
            return spec, engine

"""The platform's settings, which a senior handler can change, and the models allowed.

Each change is a row of its own, so the last one holds the settings as they are now.
"""

import json
import os

from sqlalchemy import Connection, insert, select

from backend import database
from backend.database import ROOT, now
from backend.models import AllowedModel, Handler, NewSettings, Settings
from backend.records import name_of


def model_name() -> str | None:
    """Return the model in MODEL_NAME, which takes the place of every other."""
    return os.getenv("MODEL_NAME") or None


def models_allowed() -> list[AllowedModel]:
    """Return the models the claim agent may use. A model in MODEL_NAME is free."""
    if name := model_name():
        efforts = ["default"]
        return [
            AllowedModel(
                model=name, reasoning_efforts=efforts, input_price=0, output_price=0
            )
        ]
    text = (ROOT / "data" / "models.json").read_text(encoding="utf-8")
    return [AllowedModel.model_validate(each) for each in json.loads(text)]


def get(db: Connection) -> Settings:
    """Return the settings as they are now."""
    changes = database.settings
    query = select(
        changes.c.settings, changes.c.changed_at, name_of(changes.c.changed_by)
    )
    row = db.execute(query.order_by(changes.c.change_id.desc()).limit(1)).one()
    saved, changed_at, changed_by = row
    return Settings(
        **saved,
        changed_at=changed_at,
        changed_by=changed_by,
        models=models_allowed(),
        model_name=model_name(),
    )


def change(db: Connection, new: NewSettings, by: Handler | None) -> None:
    """Save the settings, with the handler who changed them. Seeding has none."""
    db.execute(
        insert(database.settings).values(
            settings=new.model_dump(),
            changed_by=by.handler_id if by else None,
            changed_at=now(),
        )
    )

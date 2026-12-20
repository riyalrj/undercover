"""The improver's recipe, in versions. The newest is the current one."""

from typing import Any

from sqlalchemy import Connection, RowMapping, insert, select

from backend.database import ROOT, now, recipes
from backend.diffs import diff
from backend.models import Recipe
from backend.records import name_of


def add(db: Connection, **recipe: Any) -> int:
    """Save a new version of the recipe, and return its number."""
    new = insert(recipes).values(created_at=now(), **recipe)
    return db.execute(new.returning(recipes.c.version)).scalar_one()


def add_first(db: Connection) -> None:
    """Save the recipe as our team wrote it."""
    text = (ROOT / "backend" / "instructions" / "recipe.md").read_text("utf-8")
    add(
        db,
        recipe=text,
        reason="The recipe as our team wrote it.",
        proposed_by="Our team",
    )


def find(db: Connection, number: int) -> RowMapping:
    """Return one version of the recipe."""
    query = select(recipes).where(recipes.c.version == number)
    return db.execute(query).mappings().one()


def current(db: Connection) -> RowMapping:
    """Return the newest version of the recipe."""
    query = select(recipes).order_by(recipes.c.version.desc()).limit(1)
    return db.execute(query).mappings().one()


def list_recipes(db: Connection) -> list[Recipe]:
    """Return every version, newest first, with what it changed from the last one."""
    query = select(recipes, name_of(recipes.c.approved_by)).order_by(recipes.c.version)
    rows = db.execute(query).mappings().all()
    texts = ["", *(row["recipe"] for row in rows)]
    listed = [
        Recipe.model_validate(
            {
                **row,
                "approved_by": row["handler_name"],
                "current": row is rows[-1],
                "changes": diff(before, row["recipe"]) if before else [],
            }
        )
        for before, row in zip(texts, rows, strict=False)
    ]
    return listed[::-1]

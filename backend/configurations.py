"""The claim agent's configuration: its instructions, model and reasoning effort.

Every change is a new version. The current one is the newest that was kept.
"""

from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, RowMapping, insert, select, update

from backend import settings
from backend.database import ROOT, configurations, now, runs
from backend.diffs import diff
from backend.documents import contents
from backend.models import (
    Configuration,
    ConfigurationSummary,
    RunConfiguration,
    Scores,
    VersionStatus,
)
from backend.records import name_of

FIRST_MODEL = {"model": "openai/gpt-6-luna", "reasoning_effort": "low"}


def add(db: Connection, **version: Any) -> int:
    """Save a new version, and return its number."""
    new = insert(configurations).values(created_at=now(), **version)
    return db.execute(new.returning(configurations.c.version)).scalar_one()


def add_first(db: Connection) -> None:
    """Save the claim agent as our team wrote it."""
    text = (ROOT / "backend" / "instructions" / "claim.md").read_text("utf-8")
    add(
        db,
        **FIRST_MODEL,
        instructions=text,
        reason="The claim agent as our team wrote it.",
        proposed_by="Our team",
        kept=True,
    )


def find(db: Connection, number: int) -> RowMapping:
    """Return one version."""
    query = select(configurations).where(configurations.c.version == number)
    return db.execute(query).mappings().one()


def settle(db: Connection, number: int, *, kept: bool) -> None:
    """Record whether a version was kept. The newest one that was is the current one."""
    version = update(configurations).where(configurations.c.version == number)
    db.execute(version.values(kept=kept))


def current(db: Connection) -> RowMapping:
    """Return the newest version that was kept."""
    kept = select(configurations).where(configurations.c.kept)
    query = kept.order_by(configurations.c.version.desc()).limit(1)
    return db.execute(query).mappings().one()


def model_for(version: RowMapping) -> dict[str, str]:
    """Return the model a version works with, unless MODEL_NAME takes its place."""
    if name := settings.model_name():
        return {"model": name, "reasoning_effort": "default"}
    return {key: version[key] for key in ("model", "reasoning_effort")}


def to_run(version: RowMapping) -> RunConfiguration:
    """Return what the claim agent needs of a version, and nothing about its scores."""
    return RunConfiguration(
        version=version["version"],
        instructions=version["instructions"] + contents(),
        **model_for(version),
    )


def for_the_next_claim(db: Connection) -> RunConfiguration:
    """Return the current version, for a claim that is worked by name."""
    return to_run(current(db))


def for_run(db: Connection, run_id: int) -> RunConfiguration:
    """Return the version that a run uses, even if another is current by now."""
    used = select(configurations).join(runs, runs.c.version == configurations.c.version)
    row = db.execute(used.where(runs.c.run_id == run_id)).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, f"There is no run {run_id}.")
    return to_run(row)


def status(version: RowMapping, newest_kept: int) -> VersionStatus:
    """Say what became of a version."""
    if version["version"] == newest_kept:
        return "current"
    if version["kept"] is None:
        return "in_test"
    return "replaced" if version["kept"] else "rolled_back"


def read(db: Connection, held_out: dict[int, Scores]) -> list[dict[str, Any]]:
    """Return every version, newest first, with what became of it."""
    query = select(configurations, name_of(configurations.c.approved_by))
    query = query.order_by(configurations.c.version.desc())
    rows = db.execute(query).mappings().all()
    newest_kept = next(row["version"] for row in rows if row["kept"])
    return [
        {
            **row,
            "approved_by": row["handler_name"],
            "status": status(row, newest_kept),
            "held_out": held_out.get(row["version"]),
        }
        for row in rows
    ]


def list_configurations(
    db: Connection, held_out: dict[int, Scores]
) -> list[ConfigurationSummary]:
    """Return every version, newest first, with its scores on the held-out set."""
    return [
        ConfigurationSummary.model_validate(version) for version in read(db, held_out)
    ]


def get_configuration(
    db: Connection, number: int, held_out: dict[int, Scores]
) -> Configuration:
    """Return one version, with what it changed from the one it was made from."""
    versions = {version["version"]: version for version in read(db, held_out)}
    if number not in versions:
        raise HTTPException(404, f"There is no version {number}.")
    version = versions[number]
    before = versions.get(version["based_on"])
    changes = diff(before["instructions"], version["instructions"]) if before else []
    return Configuration.model_validate(
        {**version, "contents": contents(), "before": before, "changes": changes}
    )

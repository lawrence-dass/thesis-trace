"""Applied decisions cannot overwrite later review or stale snapshots."""
import pytest
from app.models import IssueStatus
from tests.conftest import requires_db
from tests.test_disposition_data_quality import mod, TODAY, _world, _spec, _snapshot, _refuses


@requires_db
async def test_later_manual_resolution_is_not_overwritten(db_session, tmp_path) -> None:
    rows, spec = await _world(db_session)
    entries = mod.load_entries(_spec(tmp_path, spec))
    await mod.apply(db_session, await mod.plan(db_session, entries, TODAY), TODAY)
    await db_session.refresh(rows["genuine"])
    rows["genuine"].detail = {**rows["genuine"].detail, "resolution": "later investigation"}
    await db_session.flush()
    await _refuses(db_session, tmp_path, spec, "already applied.*differs")


@requires_db
async def test_apply_refuses_a_stale_plan_and_rolls_back_the_batch(db_session, tmp_path) -> None:
    rows, spec = await _world(db_session)
    plans = await mod.plan(db_session, mod.load_entries(_spec(tmp_path, spec)), TODAY)
    rows["genuine"].status = IssueStatus.resolved
    rows["genuine"].detail = {**rows["genuine"].detail, "resolution": "reviewed after planning"}
    await db_session.flush()
    before = await _snapshot(db_session)
    with pytest.raises(mod.Refusal, match="changed after planning"):
        async with db_session.begin_nested():
            await mod.apply(db_session, plans, TODAY)
    assert await _snapshot(db_session) == before


@requires_db
@pytest.mark.parametrize("field,value", [("story", "another-story"), ("decided", None)])
async def test_an_incomplete_applied_record_is_refused(db_session, tmp_path, field, value) -> None:
    rows, spec = await _world(db_session)
    entries = mod.load_entries(_spec(tmp_path, spec))
    await mod.apply(db_session, await mod.plan(db_session, entries, TODAY), TODAY)
    await db_session.refresh(rows["genuine"])
    d = rows["genuine"].detail
    rows["genuine"].detail = {**d, "disposition": {**d["disposition"], field: value}}
    await db_session.flush()
    await _refuses(db_session, tmp_path, spec, "already applied.*differs")


@requires_db
async def test_a_row_moved_to_another_issuer_after_planning_is_refused(db_session, tmp_path) -> None:
    rows, spec = await _world(db_session)
    plans = await mod.plan(db_session, mod.load_entries(_spec(tmp_path, spec)), TODAY)
    rows["genuine"].accession_number = rows["other_issuer"].accession_number
    await db_session.flush()
    before = await _snapshot(db_session)
    with pytest.raises(mod.Refusal, match="changed after planning"):
        async with db_session.begin_nested():
            await mod.apply(db_session, plans, TODAY)
    assert await _snapshot(db_session) == before

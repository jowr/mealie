import datetime
import json

from mealie.core.config import get_app_settings
from mealie.db.models._model_base import SqlAlchemyBase
from mealie.db.models._model_utils.datetime import NaiveDateTime
from mealie.services.backups_v2.alchemy_exporter import AlchemyExporter
from tests.utils.alembic_reader import alembic_versions


def test_alchemy_exporter():
    settings = get_app_settings()
    exporter = AlchemyExporter(settings.DB_URL)
    data = exporter.dump()

    assert data["alembic_version"] == alembic_versions()
    assert json.dumps(data, indent=4)  # Make sure data is json-serializable

    exporter.engine.dispose()


def test_every_datetime_column_survives_a_backup():
    """Restores rebuild datetimes by column name, so an unregistered one comes back as a string.

    The failure is silent at backup time and only shows up on restore, so this asserts the two stay
    in step rather than waiting for someone to notice a broken restore.
    """
    datetime_columns = {
        column.name
        for table in SqlAlchemyBase.metadata.tables.values()
        for column in table.columns
        if isinstance(column.type, NaiveDateTime)
    }

    unregistered = datetime_columns - AlchemyExporter.look_for_datetime
    assert not unregistered, (
        f"datetime columns missing from AlchemyExporter.look_for_datetime: {sorted(unregistered)}. "
        "Add them, or they will restore as strings."
    )


def test_convert_types_leaves_json_columns_alone_and_converts_top_level_values():
    exporter = AlchemyExporter("sqlite://")
    meal_id = "2f1b5e3c-8d4a-4b6e-9c7a-1d2e3f4a5b6c"
    nested = {meal_id: [{"id": meal_id, "date": "2026-01-01"}]}
    listed = [{"id": meal_id}]
    data = {"table": [{"id": meal_id, "date": "2026-01-01", "changes": nested}, {"id": meal_id, "changes": listed}]}

    exporter.convert_types(data)
    exporter.engine.dispose()

    first, second = data["table"]
    assert first["changes"] == {meal_id: [{"id": meal_id, "date": "2026-01-01"}]}
    assert second["changes"] == [{"id": meal_id}]
    assert first["id"] == second["id"] == meal_id.replace("-", "")
    assert first["date"] == datetime.date(2026, 1, 1)

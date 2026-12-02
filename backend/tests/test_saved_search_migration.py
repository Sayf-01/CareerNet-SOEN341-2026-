# JA-1: checks the migration creates and removes the right things (op is faked, so no database needed)

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

MIGRATION = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "a7c3e9d41b26_add_saved_searches_and_notification_job_id.py"


def load_migration(op):
    # load the migration file and swap alembic's op for a fake one we can inspect
    spec = importlib.util.spec_from_file_location("ja1_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.op = op
    return module


def test_migration_follows_the_notifications_migration():
    migration = load_migration(MagicMock())
    assert migration.revision == "a7c3e9d41b26"
    assert migration.down_revision == "1dae1f3df735"


def test_upgrade_creates_saved_searches_and_adds_job_id():
    op = MagicMock()
    load_migration(op).upgrade()

    # the new table and its user_id index
    assert op.create_table.call_args.args[0] == "saved_searches"
    assert op.create_index.call_args.args[1] == "saved_searches"

    # job_id added to notifications with a foreign key to jobs that empties on delete
    assert op.batch_alter_table.call_args.args[0] == "notifications"
    batch = op.batch_alter_table.return_value.__enter__.return_value
    assert batch.add_column.call_args.args[0].name == "job_id"
    fk = batch.create_foreign_key.call_args
    assert fk.args[1] == "jobs"
    assert fk.kwargs["ondelete"] == "SET NULL"


def test_downgrade_removes_both():
    op = MagicMock()
    load_migration(op).downgrade()

    batch = op.batch_alter_table.return_value.__enter__.return_value
    batch.drop_constraint.assert_called_once_with("fk_notifications_job_id_jobs", type_="foreignkey")
    batch.drop_column.assert_called_once_with("job_id")
    op.drop_table.assert_called_once_with("saved_searches")

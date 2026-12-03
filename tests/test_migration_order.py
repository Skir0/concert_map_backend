"""Keep cross-branch table dependencies safe for a fresh database."""
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_news_exists_before_global_news_migration():
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "migrations"))
    scripts = ScriptDirectory.from_config(config)
    # Alembic emits upgrades in application order, unlike walk_revisions.
    revisions = [step.revision.revision for step in scripts._upgrade_revs("head", "base")]
    assert revisions.index("2b3c4d5e6f7a") < revisions.index("b1c2d3e4f5a6")

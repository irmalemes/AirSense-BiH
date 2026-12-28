"""create gold analytical views

Revision ID: 52b5f790a67e
Revises: a9a9c5cc6244
Create Date: 2026-12-28 10:30:24.953204

"""

from collections.abc import Sequence

from alembic import op

from airsense.analytics.views import VIEW_DEFINITIONS

# revision identifiers, used by Alembic.
revision: str = "52b5f790a67e"
down_revision: str | Sequence[str] | None = "a9a9c5cc6244"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create analytical views in dependency order."""
    for _, statement in VIEW_DEFINITIONS:
        op.execute(statement)


def downgrade() -> None:
    """Remove analytical views in reverse dependency order."""
    for name, _ in reversed(VIEW_DEFINITIONS):
        op.execute(f"DROP VIEW IF EXISTS gold.{name}")

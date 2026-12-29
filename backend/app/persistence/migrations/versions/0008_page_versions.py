"""Pagine viste sia da visitatore sia dopo l'accesso."""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_pages_run_id", "pages", type_="unique")
    op.create_unique_constraint("uq_pages_run_id", "pages", ["run_id", "url", "authenticated"])


def downgrade() -> None:
    # Il vecchio schema ammette una sola versione: resta quella del visitatore.
    op.execute(
        "DELETE FROM pages p USING pages o WHERE p.run_id = o.run_id AND p.url = o.url "
        "AND p.authenticated AND NOT o.authenticated"
    )
    op.drop_constraint("uq_pages_run_id", "pages", type_="unique")
    op.create_unique_constraint("uq_pages_run_id", "pages", ["run_id", "url"])

"""add WhatsApp delivery channel

Revision ID: 14d9d466cc86
Revises: 62eed6e615bf
Create Date: 2026-10-17 13:00:18.981827

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '14d9d466cc86'
down_revision = '62eed6e615bf'
branch_labels = None
depends_on = None



def upgrade() -> None:
    # Extend both channel enums without changing existing EMAIL rows.
    op.execute(
        "ALTER TABLE wishes MODIFY channel "
        "ENUM('EMAIL','WHATSAPP') NOT NULL"
    )

    op.execute(
        "ALTER TABLE deliveries MODIFY channel "
        "ENUM('EMAIL','WHATSAPP') NOT NULL"
    )

    # Replace the old EMAIL-only READY constraint.
    op.drop_constraint(
        "ck_wishes_ready_recipient_email",
        "wishes",
        type_="check",
    )

    op.create_check_constraint(
        "ck_wishes_ready_recipient_channel",
        "wishes",
        """
        status = 'DRAFT'
        OR (
            (
                channel = 'EMAIL'
                AND recipient_email IS NOT NULL
            )
            OR
            (
                channel = 'WHATSAPP'
                AND recipient_phone IS NOT NULL
            )
        )
        """,
    )


def downgrade() -> None:
    # Downgrade cannot safely discard a channel used by existing rows.
    connection = op.get_bind()

    wishes_count = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM wishes WHERE channel = 'WHATSAPP'"
        )
    ).scalar_one()

    deliveries_count = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM deliveries WHERE channel = 'WHATSAPP'"
        )
    ).scalar_one()

    if wishes_count or deliveries_count:
        raise RuntimeError(
            "Cannot downgrade while WhatsApp wishes or deliveries exist. "
            "Migrate or remove those records before downgrading."
        )

    op.drop_constraint(
        "ck_wishes_ready_recipient_channel",
        "wishes",
        type_="check",
    )

    op.create_check_constraint(
        "ck_wishes_ready_recipient_email",
        "wishes",
        """
        status = 'DRAFT'
        OR recipient_email IS NOT NULL
        """,
    )

    op.execute(
        "ALTER TABLE deliveries MODIFY channel ENUM('EMAIL') NOT NULL"
    )

    op.execute(
        "ALTER TABLE wishes MODIFY channel ENUM('EMAIL') NOT NULL"
    )
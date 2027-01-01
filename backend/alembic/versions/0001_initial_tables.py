"""initial_tables

Revision ID: 0001_initial_tables
Revises: 
Create Date: 2026-11-21 17:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from app.models.types import GUID

# revision identifiers, used by Alembic.
revision = '0001_initial_tables'
down_revision = None
branch_labels = None
depends_on = None

def upgrade() -> None:
    # Users table
    op.create_table(
        'users',
        sa.Column('id', GUID(), primary_key=True, nullable=False),
        sa.Column('email', sa.String(), nullable=False, unique=True),
        sa.Column('hashed_password', sa.String(), nullable=False),
        sa.Column('full_name', sa.String(), nullable=True),
        sa.Column('role', sa.String(), server_default='citizen', nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False)
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)

    # Facilities table
    op.create_table(
        'facilities',
        sa.Column('id', GUID(), primary_key=True, nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('address', sa.String(), nullable=True),
        sa.Column('capacity', sa.Integer(), nullable=True),
        sa.Column('description', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False)
    )

    # Sports table
    op.create_table(
        'sports',
        sa.Column('id', GUID(), primary_key=True, nullable=False),
        sa.Column('facility_id', GUID(), sa.ForeignKey('facilities.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('description', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False)
    )

    # Registrations table
    op.create_table(
        'registrations',
        sa.Column('id', GUID(), primary_key=True, nullable=False),
        sa.Column('user_id', GUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('facility_id', GUID(), sa.ForeignKey('facilities.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('sport_id', GUID(), sa.ForeignKey('sports.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('doctor_letter_path', sa.String(), nullable=True),
        sa.Column('status', sa.String(), server_default='pending', nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False)
    )

    # Attendance table
    op.create_table(
        'attendance',
        sa.Column('id', GUID(), primary_key=True, nullable=False),
        sa.Column('user_id', GUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('facility_id', GUID(), sa.ForeignKey('facilities.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('sport_id', GUID(), sa.ForeignKey('sports.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('timestamp', sa.DateTime(), server_default=sa.func.now(), nullable=False)
    )

def downgrade() -> None:
    op.drop_table('attendance')
    op.drop_table('registrations')
    op.drop_table('sports')
    op.drop_table('facilities')
    op.drop_index(op.f('ix_users_email'), table_name='users')
    op.drop_table('users')

"""Initial TrustAI Schema

Revision ID: 001
Revises: 
Create Date: 2025-12-03 16:48:53.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create tenants table
    op.create_table('tenants',
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('admin_email', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('subscription_tier', sa.String(length=50), nullable=True),
        sa.Column('config', sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint('tenant_id'),
        sa.UniqueConstraint('admin_email')
    )
    
    # Create model_artifacts table
    op.create_table('model_artifacts',
        sa.Column('model_id', sa.String(), nullable=False),
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('model_name', sa.String(length=255), nullable=False),
        sa.Column('model_version', sa.String(length=50), nullable=False),
        sa.Column('model_hash', sa.String(length=64), nullable=False),
        sa.Column('s3_key', sa.String(length=512), nullable=False),
        sa.Column('model_type', sa.String(length=100), nullable=True),
        sa.Column('metadata', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('is_verified', sa.Boolean(), nullable=True),
        sa.Column('attestation_data', sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint('model_id'),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.tenant_id'], )
    )
    
    # Create indexes for performance
    op.create_index('idx_tenant_admin_email', 'tenants', ['admin_email'])
    op.create_index('idx_model_artifact_tenant_id', 'model_artifacts', ['tenant_id'])
    op.create_index('idx_model_artifact_hash', 'model_artifacts', ['model_hash'])
    op.create_index('idx_model_artifact_created_at', 'model_artifacts', ['created_at'])


def downgrade() -> None:
    # Drop indexes
    op.drop_index('idx_model_artifact_created_at')
    op.drop_index('idx_model_artifact_hash')
    op.drop_index('idx_model_artifact_tenant_id')
    op.drop_index('idx_tenant_admin_email')
    
    # Drop tables
    op.drop_table('model_artifacts')
    op.drop_table('tenants')

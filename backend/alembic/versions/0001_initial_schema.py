"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-10-12 05:43:52.174594
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('users',
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('display_name', sa.String(length=120), nullable=False),
    sa.Column('organization', sa.String(length=120), nullable=True),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('token_version', sa.Integer(), nullable=False),
    sa.Column('preferences', sa.JSON(), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users'))
    )
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_users_email'), ['email'], unique=True)

    op.create_table('assessments',
    sa.Column('owner_id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('client', sa.String(length=200), nullable=True),
    sa.Column('scope', sa.Text(), nullable=False),
    sa.Column('objectives', sa.Text(), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=True),
    sa.Column('end_date', sa.Date(), nullable=True),
    sa.Column('status', sa.Enum('planning', 'active', 'review', 'completed', name='assessmentstatus', native_enum=False, length=32), nullable=False),
    sa.Column('notes', sa.Text(), nullable=False),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('is_demo', sa.Boolean(), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('planning', 'active', 'review', 'completed')", name=op.f('ck_assessments_assessmentstatus')),
    sa.CheckConstraint('end_date IS NULL OR start_date IS NULL OR end_date >= start_date', name=op.f('ck_assessments_dates_ordered')),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_assessments_owner_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_assessments'))
    )
    with op.batch_alter_table('assessments', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_assessments_owner_id'), ['owner_id'], unique=False)
        batch_op.create_index('ix_assessments_owner_id_updated_at', ['owner_id', 'updated_at'], unique=False)

    op.create_table('assets',
    sa.Column('assessment_id', sa.String(length=36), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('asset_type', sa.Enum('host', 'domain', 'ip_address', 'web_application', 'api', 'network_device', 'cloud_resource', 'other', name='assettype', native_enum=False, length=32), nullable=False),
    sa.Column('address', sa.String(length=255), nullable=True),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('status', sa.Enum('in_scope', 'out_of_scope', 'discovered', 'needs_review', name='assetstatus', native_enum=False, length=32), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("asset_type IN ('host', 'domain', 'ip_address', 'web_application', 'api', 'network_device', 'cloud_resource', 'other')", name=op.f('ck_assets_assettype')),
    sa.CheckConstraint("status IN ('in_scope', 'out_of_scope', 'discovered', 'needs_review')", name=op.f('ck_assets_assetstatus')),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_assets_assessment_id_assessments'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_assets')),
    sa.UniqueConstraint('assessment_id', 'name', name='uq_assets_assessment_name')
    )
    with op.batch_alter_table('assets', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_assets_assessment_id'), ['assessment_id'], unique=False)

    op.create_table('evidence',
    sa.Column('assessment_id', sa.String(length=36), nullable=False),
    sa.Column('filename', sa.String(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('collected_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('content_type', sa.String(length=100), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('storage_key', sa.String(length=100), nullable=False),
    sa.Column('uploaded_by_id', sa.String(length=36), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_evidence_assessment_id_assessments'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['uploaded_by_id'], ['users.id'], name=op.f('fk_evidence_uploaded_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_evidence')),
    sa.UniqueConstraint('storage_key', name=op.f('uq_evidence_storage_key'))
    )
    with op.batch_alter_table('evidence', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_evidence_assessment_id'), ['assessment_id'], unique=False)

    op.create_table('findings',
    sa.Column('assessment_id', sa.String(length=36), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('severity', sa.Enum('critical', 'high', 'medium', 'low', 'informational', name='severity', native_enum=False, length=32), nullable=False),
    sa.Column('status', sa.Enum('draft', 'needs_review', 'confirmed', 'remediated', 'false_positive', name='findingstatus', native_enum=False, length=32), nullable=False),
    sa.Column('impact', sa.Text(), nullable=False),
    sa.Column('likelihood', sa.Enum('low', 'medium', 'high', name='likelihood', native_enum=False, length=32), nullable=True),
    sa.Column('reproduction_steps', sa.Text(), nullable=False),
    sa.Column('reference_links', sa.JSON(), nullable=False),
    sa.Column('cwe', sa.String(length=20), nullable=True),
    sa.Column('cvss_score', sa.Float(), nullable=True),
    sa.Column('cvss_vector', sa.String(length=120), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("likelihood IN ('low', 'medium', 'high')", name=op.f('ck_findings_likelihood')),
    sa.CheckConstraint("severity IN ('critical', 'high', 'medium', 'low', 'informational')", name=op.f('ck_findings_severity')),
    sa.CheckConstraint("status IN ('draft', 'needs_review', 'confirmed', 'remediated', 'false_positive')", name=op.f('ck_findings_findingstatus')),
    sa.CheckConstraint('cvss_score IS NULL OR (cvss_score >= 0 AND cvss_score <= 10)', name=op.f('ck_findings_cvss_range')),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_findings_assessment_id_assessments'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_findings')),
    sa.UniqueConstraint('assessment_id', 'number', name='uq_findings_assessment_number')
    )
    with op.batch_alter_table('findings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_findings_assessment_id'), ['assessment_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_findings_severity'), ['severity'], unique=False)
        batch_op.create_index(batch_op.f('ix_findings_status'), ['status'], unique=False)

    op.create_table('graph_edges',
    sa.Column('assessment_id', sa.String(length=36), nullable=False),
    sa.Column('source_type', sa.Enum('asset', 'service', 'finding', 'evidence', 'note', 'remediation', name='edgenodetype', native_enum=False, length=32), nullable=False),
    sa.Column('source_id', sa.String(length=36), nullable=False),
    sa.Column('target_type', sa.Enum('asset', 'service', 'finding', 'evidence', 'note', 'remediation', name='edgenodetype', native_enum=False, length=32), nullable=False),
    sa.Column('target_id', sa.String(length=36), nullable=False),
    sa.Column('relation_type', sa.Enum('affects', 'supports', 'references', 'captured_from', 'related_to', 'leads_to', 'contains', 'exposes', 'has_remediation', name='relationtype', native_enum=False, length=32), nullable=False),
    sa.Column('confidence', sa.Enum('confirmed', 'inferred', 'unverified', name='confidence', native_enum=False, length=32), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('created_by_id', sa.String(length=36), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("confidence IN ('confirmed', 'inferred', 'unverified')", name=op.f('ck_graph_edges_confidence')),
    sa.CheckConstraint("relation_type IN ('affects', 'supports', 'references', 'captured_from', 'related_to', 'leads_to', 'contains', 'exposes', 'has_remediation')", name=op.f('ck_graph_edges_relationtype')),
    sa.CheckConstraint("source_type IN ('asset', 'service', 'finding', 'evidence', 'note', 'remediation')", name=op.f('ck_graph_edges_edgesourcetype')),
    sa.CheckConstraint("target_type IN ('asset', 'service', 'finding', 'evidence', 'note', 'remediation')", name=op.f('ck_graph_edges_edgetargettype')),
    sa.CheckConstraint('NOT (source_type = target_type AND source_id = target_id)', name=op.f('ck_graph_edges_no_self_loop')),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_graph_edges_assessment_id_assessments'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_graph_edges_created_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_graph_edges')),
    sa.UniqueConstraint('assessment_id', 'source_type', 'source_id', 'relation_type', 'target_type', 'target_id', name='uq_graph_edges_unique_edge')
    )
    with op.batch_alter_table('graph_edges', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_graph_edges_assessment_id'), ['assessment_id'], unique=False)
        batch_op.create_index('ix_graph_edges_source', ['source_type', 'source_id'], unique=False)
        batch_op.create_index('ix_graph_edges_target', ['target_type', 'target_id'], unique=False)

    op.create_table('notes',
    sa.Column('assessment_id', sa.String(length=36), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('created_by_id', sa.String(length=36), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_notes_assessment_id_assessments'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], name=op.f('fk_notes_created_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notes'))
    )
    with op.batch_alter_table('notes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_notes_assessment_id'), ['assessment_id'], unique=False)

    op.create_table('reports',
    sa.Column('assessment_id', sa.String(length=36), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('template', sa.Enum('standard', 'technical', 'retest', name='reporttemplate', native_enum=False, length=32), nullable=False),
    sa.Column('status', sa.Enum('draft', 'final', name='reportstatus', native_enum=False, length=32), nullable=False),
    sa.Column('author', sa.String(length=120), nullable=False),
    sa.Column('executive_summary', sa.Text(), nullable=False),
    sa.Column('methodology', sa.Text(), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("status IN ('draft', 'final')", name=op.f('ck_reports_reportstatus')),
    sa.CheckConstraint("template IN ('standard', 'technical', 'retest')", name=op.f('ck_reports_reporttemplate')),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_reports_assessment_id_assessments'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_reports'))
    )
    with op.batch_alter_table('reports', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_reports_assessment_id'), ['assessment_id'], unique=False)

    op.create_table('note_revisions',
    sa.Column('note_id', sa.String(length=36), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('edited_by_id', sa.String(length=36), nullable=True),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['edited_by_id'], ['users.id'], name=op.f('fk_note_revisions_edited_by_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['note_id'], ['notes.id'], name=op.f('fk_note_revisions_note_id_notes'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_note_revisions')),
    sa.UniqueConstraint('note_id', 'revision', name='uq_note_revisions_note_revision')
    )
    with op.batch_alter_table('note_revisions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_note_revisions_note_id'), ['note_id'], unique=False)

    op.create_table('remediations',
    sa.Column('assessment_id', sa.String(length=36), nullable=False),
    sa.Column('finding_id', sa.String(length=36), nullable=False),
    sa.Column('title', sa.String(length=255), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('priority', sa.Enum('immediate', 'short_term', 'long_term', name='remediationpriority', native_enum=False, length=32), nullable=False),
    sa.Column('status', sa.Enum('open', 'in_progress', 'implemented', 'verified', name='remediationstatus', native_enum=False, length=32), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("priority IN ('immediate', 'short_term', 'long_term')", name=op.f('ck_remediations_remediationpriority')),
    sa.CheckConstraint("status IN ('open', 'in_progress', 'implemented', 'verified')", name=op.f('ck_remediations_remediationstatus')),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_remediations_assessment_id_assessments'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['finding_id'], ['findings.id'], name=op.f('fk_remediations_finding_id_findings'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_remediations'))
    )
    with op.batch_alter_table('remediations', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_remediations_assessment_id'), ['assessment_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_remediations_finding_id'), ['finding_id'], unique=False)

    op.create_table('report_assets',
    sa.Column('report_id', sa.String(length=36), nullable=False),
    sa.Column('asset_id', sa.String(length=36), nullable=False),
    sa.ForeignKeyConstraint(['asset_id'], ['assets.id'], name=op.f('fk_report_assets_asset_id_assets'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['report_id'], ['reports.id'], name=op.f('fk_report_assets_report_id_reports'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('report_id', 'asset_id', name=op.f('pk_report_assets'))
    )
    op.create_table('report_evidence',
    sa.Column('report_id', sa.String(length=36), nullable=False),
    sa.Column('evidence_id', sa.String(length=36), nullable=False),
    sa.ForeignKeyConstraint(['evidence_id'], ['evidence.id'], name=op.f('fk_report_evidence_evidence_id_evidence'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['report_id'], ['reports.id'], name=op.f('fk_report_evidence_report_id_reports'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('report_id', 'evidence_id', name=op.f('pk_report_evidence'))
    )
    op.create_table('report_findings',
    sa.Column('report_id', sa.String(length=36), nullable=False),
    sa.Column('finding_id', sa.String(length=36), nullable=False),
    sa.ForeignKeyConstraint(['finding_id'], ['findings.id'], name=op.f('fk_report_findings_finding_id_findings'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['report_id'], ['reports.id'], name=op.f('fk_report_findings_report_id_reports'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('report_id', 'finding_id', name=op.f('pk_report_findings'))
    )
    op.create_table('services',
    sa.Column('asset_id', sa.String(length=36), nullable=False),
    sa.Column('assessment_id', sa.String(length=36), nullable=False),
    sa.Column('port', sa.Integer(), nullable=False),
    sa.Column('protocol', sa.Enum('tcp', 'udp', 'sctp', name='protocol', native_enum=False, length=32), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('version', sa.String(length=100), nullable=True),
    sa.Column('notes', sa.Text(), nullable=False),
    sa.Column('id', sa.String(length=36), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint("protocol IN ('tcp', 'udp', 'sctp')", name=op.f('ck_services_protocol')),
    sa.CheckConstraint('port >= 1 AND port <= 65535', name=op.f('ck_services_port_range')),
    sa.ForeignKeyConstraint(['assessment_id'], ['assessments.id'], name=op.f('fk_services_assessment_id_assessments'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['asset_id'], ['assets.id'], name=op.f('fk_services_asset_id_assets'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_services')),
    sa.UniqueConstraint('asset_id', 'port', 'protocol', name='uq_services_asset_port_protocol')
    )
    with op.batch_alter_table('services', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_services_assessment_id'), ['assessment_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_services_asset_id'), ['asset_id'], unique=False)

    op.create_table('report_remediations',
    sa.Column('report_id', sa.String(length=36), nullable=False),
    sa.Column('remediation_id', sa.String(length=36), nullable=False),
    sa.ForeignKeyConstraint(['remediation_id'], ['remediations.id'], name=op.f('fk_report_remediations_remediation_id_remediations'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['report_id'], ['reports.id'], name=op.f('fk_report_remediations_report_id_reports'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('report_id', 'remediation_id', name=op.f('pk_report_remediations'))
    )


def downgrade() -> None:
    op.drop_table('report_remediations')
    with op.batch_alter_table('services', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_services_asset_id'))
        batch_op.drop_index(batch_op.f('ix_services_assessment_id'))

    op.drop_table('services')
    op.drop_table('report_findings')
    op.drop_table('report_evidence')
    op.drop_table('report_assets')
    with op.batch_alter_table('remediations', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_remediations_finding_id'))
        batch_op.drop_index(batch_op.f('ix_remediations_assessment_id'))

    op.drop_table('remediations')
    with op.batch_alter_table('note_revisions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_note_revisions_note_id'))

    op.drop_table('note_revisions')
    with op.batch_alter_table('reports', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_reports_assessment_id'))

    op.drop_table('reports')
    with op.batch_alter_table('notes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_notes_assessment_id'))

    op.drop_table('notes')
    with op.batch_alter_table('graph_edges', schema=None) as batch_op:
        batch_op.drop_index('ix_graph_edges_target')
        batch_op.drop_index('ix_graph_edges_source')
        batch_op.drop_index(batch_op.f('ix_graph_edges_assessment_id'))

    op.drop_table('graph_edges')
    with op.batch_alter_table('findings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_findings_status'))
        batch_op.drop_index(batch_op.f('ix_findings_severity'))
        batch_op.drop_index(batch_op.f('ix_findings_assessment_id'))

    op.drop_table('findings')
    with op.batch_alter_table('evidence', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_evidence_assessment_id'))

    op.drop_table('evidence')
    with op.batch_alter_table('assets', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_assets_assessment_id'))

    op.drop_table('assets')
    with op.batch_alter_table('assessments', schema=None) as batch_op:
        batch_op.drop_index('ix_assessments_owner_id_updated_at')
        batch_op.drop_index(batch_op.f('ix_assessments_owner_id'))

    op.drop_table('assessments')
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_email'))

    op.drop_table('users')

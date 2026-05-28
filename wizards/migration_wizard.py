# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class MigrationWizard(models.TransientModel):
    _name = 'migration.wizard'
    _description = 'Quick Migration Setup Wizard'

    step = fields.Selection([
        ('connection', 'Connections'),
        ('mapping', 'Field Mapping'),
        ('options', 'Options'),
        ('review', 'Review'),
    ], default='connection', required=True)

    # Job reference (set after step 1)
    job_id = fields.Many2one('migration.job', string='Migration Job')

    # Step 1: Connection
    job_name = fields.Char(string='Job Name', required=True)
    source_host = fields.Char(string='Source Host', default='localhost')
    source_port = fields.Integer(string='Source Port', default=5432)
    source_db = fields.Char(string='Source Database', required=True)
    source_user = fields.Char(string='Source User', default='odoo')
    source_password = fields.Char(string='Source Password')

    target_host = fields.Char(string='Target Host', default='localhost')
    target_port = fields.Integer(string='Target Port', default=5432)
    target_db = fields.Char(string='Target Database', required=True)
    target_user = fields.Char(string='Target User', default='odoo')
    target_password = fields.Char(string='Target Password')

    source_model = fields.Char(string='Source Table/Model')
    target_model = fields.Char(string='Target Table/Model')

    # Step 2: Auto-discover columns
    discovered_columns = fields.Text(string='Discovered Columns', readonly=True)

    # Step 3: Options
    batch_size = fields.Integer(string='Batch Size', default=500)
    worker_count = fields.Integer(string='Workers', default=4)
    dry_run = fields.Boolean(string='Dry Run', default=False)

    def action_test_and_discover(self):
        """Test connection and auto-discover columns from source table."""
        import psycopg2
        try:
            conn = psycopg2.connect(
                host=self.source_host, port=self.source_port,
                dbname=self.source_db, user=self.source_user,
                password=self.source_password, connect_timeout=5,
            )
            table = self.source_model.replace('.', '_')
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_name = %s ORDER BY ordinal_position",
                    (table,)
                )
                cols = cur.fetchall()
                self.discovered_columns = '\n'.join(
                    f"{col[0]} ({col[1]})" for col in cols
                )
            conn.close()
            self.step = 'mapping'
        except Exception as e:
            raise UserError(_("Connection failed: %s") % str(e))
        return self._reopen()

    def action_create_job(self):
        """Create the migration job from wizard data."""
        job = self.env['migration.job'].create({
            'name': self.job_name,
            'source_host': self.source_host,
            'source_port': self.source_port,
            'source_db': self.source_db,
            'source_user': self.source_user,
            'source_password': self.source_password,
            'target_host': self.target_host,
            'target_port': self.target_port,
            'target_db': self.target_db,
            'target_user': self.target_user,
            'target_password': self.target_password,
            'source_model': self.source_model,
            'target_model': self.target_model or self.source_model,
            'batch_size': self.batch_size,
            'worker_count': self.worker_count,
            'dry_run': self.dry_run,
        })
        self.job_id = job
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'migration.job',
            'res_id': job.id,
            'view_mode': 'form',
        }

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

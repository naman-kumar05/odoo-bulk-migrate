# -*- coding: utf-8 -*-
import logging
import threading
import psycopg2
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class MigrationJob(models.Model):
    _name = 'migration.job'
    _description = 'Migration Job'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(string='Job Name', required=True, tracking=True)
    reference = fields.Char(string='Reference', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('validated', 'Validated'),
        ('running', 'Running'),
        ('paused', 'Paused'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    # Source connection
    source_host = fields.Char(string='Source Host', required=True, default='localhost')
    source_port = fields.Integer(string='Source Port', default=5432)
    source_db = fields.Char(string='Source Database', required=True)
    source_user = fields.Char(string='Source User', required=True, default='odoo')
    source_password = fields.Char(string='Source Password', required=True)

    # Target connection
    target_host = fields.Char(string='Target Host', required=True, default='localhost')
    target_port = fields.Integer(string='Target Port', default=5432)
    target_db = fields.Char(string='Target Database', required=True)
    target_user = fields.Char(string='Target User', required=True, default='odoo')
    target_password = fields.Char(string='Target Password', required=True)

    # Configuration
    source_model = fields.Char(string='Source Model/Table', required=True)
    target_model = fields.Char(string='Target Model/Table', required=True)
    batch_size = fields.Integer(string='Batch Size', default=500, required=True)
    worker_count = fields.Integer(string='Parallel Workers', default=4, required=True)
    dry_run = fields.Boolean(string='Dry Run', default=False,
                             help='Validate without writing to target database')
    enable_rollback = fields.Boolean(string='Enable Rollback', default=True)
    domain_filter = fields.Char(string='Domain Filter', default='[]',
                                help='Python domain to filter source records')

    # Progress
    total_records = fields.Integer(string='Total Records', readonly=True)
    processed_records = fields.Integer(string='Processed', readonly=True)
    failed_records = fields.Integer(string='Failed', readonly=True)
    skipped_records = fields.Integer(string='Skipped', readonly=True)
    progress = fields.Float(string='Progress %', compute='_compute_progress', store=True)

    # Timing
    started_at = fields.Datetime(string='Started At', readonly=True)
    finished_at = fields.Datetime(string='Finished At', readonly=True)
    duration = fields.Char(string='Duration', compute='_compute_duration')

    # Relations
    mapping_ids = fields.One2many('migration.mapping', 'job_id', string='Field Mappings')
    log_ids = fields.One2many('migration.log', 'job_id', string='Logs')
    log_count = fields.Integer(compute='_compute_log_count')
    error_count = fields.Integer(compute='_compute_error_count')

    notes = fields.Text(string='Notes')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('reference'):
                vals['reference'] = self.env['ir.sequence'].next_by_code('migration.job') or '/'
        return super().create(vals_list)

    @api.depends('total_records', 'processed_records')
    def _compute_progress(self):
        for job in self:
            if job.total_records > 0:
                job.progress = (job.processed_records / job.total_records) * 100
            else:
                job.progress = 0.0

    def _compute_duration(self):
        for job in self:
            if job.started_at and job.finished_at:
                delta = job.finished_at - job.started_at
                hours, rem = divmod(delta.seconds, 3600)
                minutes, seconds = divmod(rem, 60)
                job.duration = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
            elif job.started_at:
                delta = datetime.now() - job.started_at
                hours, rem = divmod(int(delta.total_seconds()), 3600)
                minutes, seconds = divmod(rem, 60)
                job.duration = f"{hours:02d}:{minutes:02d}:{seconds:02d} (running)"
            else:
                job.duration = '--'

    def _compute_log_count(self):
        for job in self:
            job.log_count = self.env['migration.log'].search_count([('job_id', '=', job.id)])

    def _compute_error_count(self):
        for job in self:
            job.error_count = self.env['migration.log'].search_count([
                ('job_id', '=', job.id),
                ('level', '=', 'error'),
            ])

    def _get_source_connection(self):
        """Establish connection to source database."""
        try:
            conn = psycopg2.connect(
                host=self.source_host,
                port=self.source_port,
                dbname=self.source_db,
                user=self.source_user,
                password=self.source_password,
                connect_timeout=10,
            )
            return conn
        except Exception as e:
            raise UserError(_("Cannot connect to source database: %s") % str(e))

    def _get_target_connection(self):
        """Establish connection to target database."""
        try:
            conn = psycopg2.connect(
                host=self.target_host,
                port=self.target_port,
                dbname=self.target_db,
                user=self.target_user,
                password=self.target_password,
                connect_timeout=10,
            )
            return conn
        except Exception as e:
            raise UserError(_("Cannot connect to target database: %s") % str(e))

    def action_test_connections(self):
        """Test both source and target DB connections."""
        self.ensure_one()
        src = self._get_source_connection()
        src.close()
        tgt = self._get_target_connection()
        tgt.close()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Connection Test'),
                'message': _('Both source and target connections successful!'),
                'type': 'success',
            }
        }

    def action_validate(self):
        """Validate job configuration and count source records."""
        self.ensure_one()
        if not self.mapping_ids:
            raise ValidationError(_("Please define at least one field mapping before validating."))

        src_conn = self._get_source_connection()
        try:
            with src_conn.cursor() as cur:
                # Build source table name from model (convert dots to underscores)
                table = self.source_model.replace('.', '_')
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                count = cur.fetchone()[0]
                self.total_records = count
        finally:
            src_conn.close()

        self.state = 'validated'
        self._log('info', f"Validation complete. Found {self.total_records} records to migrate.")
        return True

    def action_start(self):
        """Launch parallel migration in background thread."""
        self.ensure_one()
        if self.state not in ('validated', 'paused'):
            raise UserError(_("Job must be validated before starting."))

        self.write({
            'state': 'running',
            'started_at': fields.Datetime.now(),
            'processed_records': 0,
            'failed_records': 0,
            'skipped_records': 0,
        })

        # Run in background thread to avoid blocking the UI
        thread = threading.Thread(
            target=self._run_migration_threaded,
            args=(self.env.cr.dbname, self.id),
            daemon=True,
        )
        thread.start()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Migration Started'),
                'message': _('Migration job "%s" is now running in background.') % self.name,
                'type': 'info',
            }
        }

    def _run_migration_threaded(self, dbname, job_id):
        """Background thread entry point for migration."""
        # Create a new environment in this thread
        import odoo
        with odoo.api.Environment.manage():
            registry = odoo.registry(dbname)
            with registry.cursor() as cr:
                env = odoo.api.Environment(cr, odoo.SUPERUSER_ID, {})
                job = env['migration.job'].browse(job_id)
                try:
                    job._execute_migration()
                except Exception as e:
                    _logger.exception("Migration job %s failed", job_id)
                    job._log('error', f"Fatal error: {str(e)}")
                    job.write({'state': 'failed', 'finished_at': fields.Datetime.now()})
                    cr.commit()

    def _execute_migration(self):
        """Core migration logic with parallel workers."""
        self.ensure_one()
        src_table = self.source_model.replace('.', '_')
        tgt_table = self.target_model.replace('.', '_')

        # Build column list from mappings
        src_columns = [m.source_field for m in self.mapping_ids]
        tgt_columns = [m.target_field for m in self.mapping_ids]

        # Fetch total count
        src_conn = self._get_source_connection()
        try:
            with src_conn.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) FROM {src_table}")
                total = cur.fetchone()[0]
                self.total_records = total
        finally:
            src_conn.close()

        if total == 0:
            self._log('warning', "No records found in source table.")
            self.write({'state': 'done', 'finished_at': fields.Datetime.now()})
            self.env.cr.commit()
            return

        # Split work into batches
        batches = []
        offset = 0
        while offset < total:
            batches.append(offset)
            offset += self.batch_size

        self._log('info', f"Starting migration: {total} records, {len(batches)} batches, {self.worker_count} workers")
        self.env.cr.commit()

        # Process batches in parallel
        lock = threading.Lock()
        processed = 0
        failed = 0

        def process_batch(batch_offset):
            nonlocal processed, failed
            src = None
            tgt = None
            try:
                src = psycopg2.connect(
                    host=self.source_host, port=self.source_port, dbname=self.source_db,
                    user=self.source_user, password=self.source_password,
                )
                if not self.dry_run:
                    tgt = psycopg2.connect(
                        host=self.target_host, port=self.target_port, dbname=self.target_db,
                        user=self.target_user, password=self.target_password,
                    )

                cols_str = ', '.join(src_columns)
                with src.cursor() as src_cur:
                    src_cur.execute(
                        f"SELECT {cols_str} FROM {src_table} ORDER BY id LIMIT %s OFFSET %s",
                        (self.batch_size, batch_offset)
                    )
                    rows = src_cur.fetchall()

                if not self.dry_run and rows and tgt:
                    tgt_cols_str = ', '.join(tgt_columns)
                    placeholders = ', '.join(['%s'] * len(tgt_columns))
                    # Apply field transformations
                    transformed_rows = []
                    for row in rows:
                        transformed = self._apply_transformations(row)
                        transformed_rows.append(transformed)

                    with tgt.cursor() as tgt_cur:
                        tgt_cur.executemany(
                            f"INSERT INTO {tgt_table} ({tgt_cols_str}) VALUES ({placeholders}) "
                            f"ON CONFLICT DO NOTHING",
                            transformed_rows,
                        )
                    tgt.commit()

                batch_processed = len(rows)
                with lock:
                    processed += batch_processed
                return batch_processed, 0

            except Exception as e:
                _logger.error("Batch at offset %s failed: %s", batch_offset, str(e))
                with lock:
                    failed += self.batch_size
                return 0, self.batch_size
            finally:
                if src:
                    src.close()
                if tgt:
                    tgt.close()

        with ThreadPoolExecutor(max_workers=self.worker_count) as executor:
            futures = {executor.submit(process_batch, offset): offset for offset in batches}
            completed_batches = 0
            for future in as_completed(futures):
                batch_processed, batch_failed = future.result()
                completed_batches += 1
                # Update progress every 10 batches to reduce DB writes
                if completed_batches % 10 == 0 or completed_batches == len(batches):
                    self.write({
                        'processed_records': processed,
                        'failed_records': failed,
                    })
                    self.env.cr.commit()

        final_state = 'done' if failed == 0 else 'failed'
        self.write({
            'state': final_state,
            'processed_records': processed,
            'failed_records': failed,
            'finished_at': fields.Datetime.now(),
        })
        self._log('info', f"Migration complete. Processed: {processed}, Failed: {failed}")
        self.env.cr.commit()

    def _apply_transformations(self, row):
        """Apply field transformation rules to a row."""
        result = []
        for idx, mapping in enumerate(self.mapping_ids):
            value = row[idx] if idx < len(row) else None
            if mapping.transformation == 'uppercase' and isinstance(value, str):
                value = value.upper()
            elif mapping.transformation == 'lowercase' and isinstance(value, str):
                value = value.lower()
            elif mapping.transformation == 'strip' and isinstance(value, str):
                value = value.strip()
            elif mapping.transformation == 'default' and value is None:
                value = mapping.default_value
            result.append(value)
        return tuple(result)

    def action_pause(self):
        self.ensure_one()
        if self.state == 'running':
            self.state = 'paused'
            self._log('info', "Migration paused by user.")

    def action_cancel(self):
        self.ensure_one()
        if self.state in ('draft', 'validated', 'paused'):
            self.state = 'cancelled'
            self._log('info', "Migration cancelled by user.")

    def action_reset(self):
        self.ensure_one()
        self.write({
            'state': 'draft',
            'processed_records': 0,
            'failed_records': 0,
            'skipped_records': 0,
            'total_records': 0,
            'started_at': False,
            'finished_at': False,
        })

    def action_view_logs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Migration Logs'),
            'res_model': 'migration.log',
            'view_mode': 'list,form',
            'domain': [('job_id', '=', self.id)],
            'context': {'default_job_id': self.id},
        }

    def _log(self, level, message):
        """Create a log entry for this job."""
        self.env['migration.log'].create({
            'job_id': self.id,
            'level': level,
            'message': message,
        })

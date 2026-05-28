# -*- coding: utf-8 -*-
import logging
from odoo import models, fields, api

_logger = logging.getLogger(__name__)


class MigrationWorker(models.Model):
    """Tracks individual parallel worker status during migration."""
    _name = 'migration.worker'
    _description = 'Migration Worker'
    _order = 'worker_index'

    job_id = fields.Many2one('migration.job', string='Job',
                              required=True, ondelete='cascade')
    worker_index = fields.Integer(string='Worker #')
    state = fields.Selection([
        ('idle', 'Idle'),
        ('running', 'Running'),
        ('done', 'Done'),
        ('error', 'Error'),
    ], string='State', default='idle')
    current_offset = fields.Integer(string='Current Offset')
    records_processed = fields.Integer(string='Records Processed')
    records_failed = fields.Integer(string='Records Failed')
    last_error = fields.Text(string='Last Error')
    started_at = fields.Datetime(string='Started At')
    finished_at = fields.Datetime(string='Finished At')

    @api.model
    def register_worker(self, job_id, worker_index):
        """Create or reset a worker record."""
        existing = self.search([
            ('job_id', '=', job_id),
            ('worker_index', '=', worker_index),
        ], limit=1)
        if existing:
            existing.write({
                'state': 'idle',
                'records_processed': 0,
                'records_failed': 0,
                'last_error': False,
                'started_at': False,
                'finished_at': False,
            })
            return existing
        return self.create({
            'job_id': job_id,
            'worker_index': worker_index,
        })

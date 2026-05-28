# -*- coding: utf-8 -*-
from odoo import models, fields


class MigrationLog(models.Model):
    _name = 'migration.log'
    _description = 'Migration Log Entry'
    _order = 'create_date desc'
    _rec_name = 'message'

    job_id = fields.Many2one('migration.job', string='Job', required=True, ondelete='cascade')
    level = fields.Selection([
        ('debug', 'Debug'),
        ('info', 'Info'),
        ('warning', 'Warning'),
        ('error', 'Error'),
    ], string='Level', default='info', required=True)
    message = fields.Text(string='Message', required=True)
    record_id = fields.Integer(string='Source Record ID')
    batch_offset = fields.Integer(string='Batch Offset')
    traceback = fields.Text(string='Traceback')
    create_date = fields.Datetime(string='Timestamp', readonly=True)

    def action_copy_message(self):
        """Return notification with message text for clipboard."""
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': self.message,
                'type': 'info',
            }
        }

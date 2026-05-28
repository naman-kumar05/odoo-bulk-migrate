# -*- coding: utf-8 -*-
import json
from odoo import http
from odoo.http import request


class MigrationController(http.Controller):

    @http.route('/migration/status/<int:job_id>', type='json', auth='user')
    def get_job_status(self, job_id):
        """Return live status of a migration job (for frontend polling)."""
        job = request.env['migration.job'].browse(job_id)
        if not job.exists():
            return {'error': 'Job not found'}
        return {
            'id': job.id,
            'name': job.name,
            'state': job.state,
            'progress': job.progress,
            'total_records': job.total_records,
            'processed_records': job.processed_records,
            'failed_records': job.failed_records,
            'duration': job.duration,
        }

    @http.route('/migration/logs/<int:job_id>', type='json', auth='user')
    def get_job_logs(self, job_id, limit=50, level=None):
        """Return recent log entries for a job."""
        domain = [('job_id', '=', job_id)]
        if level:
            domain.append(('level', '=', level))
        logs = request.env['migration.log'].search(domain, limit=limit, order='create_date desc')
        return [{
            'id': l.id,
            'level': l.level,
            'message': l.message,
            'timestamp': l.create_date.isoformat() if l.create_date else None,
        } for l in logs]

    @http.route('/migration/pause/<int:job_id>', type='json', auth='user', methods=['POST'])
    def pause_job(self, job_id):
        """Pause a running migration job."""
        job = request.env['migration.job'].browse(job_id)
        if job.exists() and job.state == 'running':
            job.action_pause()
            return {'success': True}
        return {'success': False, 'reason': 'Job not running'}

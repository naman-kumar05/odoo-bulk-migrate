# -*- coding: utf-8 -*-
{
    'name': 'Odoo Bulk Migrate',
    'version': '19.0.1.0.0',
    'category': 'Technical',
    'summary': 'Parallel data migration tool for Odoo instances',
    'description': """
Odoo Bulk Migrate
=================
A high-performance parallel data migration tool for migrating data between
Odoo instances. Supports configurable field mappings, parallel worker threads,
progress tracking, error handling, and rollback capabilities.

Features:
- Parallel migration with configurable worker count
- Field mapping with transformation rules
- Real-time progress tracking
- Error logging and retry logic
- Dry-run mode for validation
- Batch size configuration
    """,
    'author': 'Your Company',
    'website': 'https://github.com/yourorg/odoo-bulk-migrate',
    'license': 'LGPL-3',
    'depends': ['base', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'security/migration_security.xml',
        'data/migration_sequence.xml',
        'views/migration_job_views.xml',
        'views/migration_mapping_views.xml',
        'views/migration_log_views.xml',
        'views/migration_menu.xml',
        'wizards/migration_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'odoo_bulk_migrate/static/src/js/migration_dashboard.js',
            'odoo_bulk_migrate/static/src/css/migration.css',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}

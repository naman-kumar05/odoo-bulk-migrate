# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class MigrationMapping(models.Model):
    _name = 'migration.mapping'
    _description = 'Migration Field Mapping'
    _order = 'sequence, id'

    job_id = fields.Many2one('migration.job', string='Migration Job',
                              required=True, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    source_field = fields.Char(string='Source Field', required=True)
    target_field = fields.Char(string='Target Field', required=True)
    field_type = fields.Selection([
        ('char', 'Text'),
        ('integer', 'Integer'),
        ('float', 'Float'),
        ('boolean', 'Boolean'),
        ('date', 'Date'),
        ('datetime', 'Datetime'),
        ('many2one', 'Many2one ID'),
        ('json', 'JSON'),
    ], string='Field Type', default='char', required=True)
    transformation = fields.Selection([
        ('none', 'None'),
        ('uppercase', 'Uppercase'),
        ('lowercase', 'Lowercase'),
        ('strip', 'Strip Whitespace'),
        ('default', 'Use Default Value'),
        ('custom', 'Custom Expression'),
    ], string='Transformation', default='none')
    default_value = fields.Char(string='Default Value')
    custom_expression = fields.Text(string='Custom Expression',
                                    help='Python expression. Use `value` for source value.')
    is_key = fields.Boolean(string='Is Key Field',
                            help='Use this field as unique key for upsert operations')
    skip_if_empty = fields.Boolean(string='Skip if Empty', default=False)
    notes = fields.Char(string='Notes')

    @api.constrains('source_field', 'target_field')
    def _check_field_names(self):
        for rec in self:
            if not rec.source_field.replace('_', '').replace('.', '').isalnum():
                raise ValidationError(_("Source field name contains invalid characters."))
            if not rec.target_field.replace('_', '').replace('.', '').isalnum():
                raise ValidationError(_("Target field name contains invalid characters."))

    @api.onchange('source_field')
    def _onchange_source_field(self):
        """Auto-fill target field if empty."""
        if self.source_field and not self.target_field:
            self.target_field = self.source_field

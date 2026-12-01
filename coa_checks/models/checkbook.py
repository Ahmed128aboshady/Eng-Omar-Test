# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class CoaCheckbook(models.Model):
    _name = 'coa.checkbook'
    _description = 'Bank Checkbook'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(string='Checkbook Name', required=True, tracking=True)
    journal_id = fields.Many2one(
        'account.journal', string='Bank Journal', required=True,
        domain="[('type', '=', 'bank'), ('company_id', '=', company_id)]",
        tracking=True)
    prefix = fields.Char(string='Serial Prefix')
    start_number = fields.Integer(string='Start Number', required=True, default=1001)
    end_number = fields.Integer(string='End Number', required=True, default=1050)
    padding = fields.Integer(string='Zero Padding', default=0)
    notes_payable_account_id = fields.Many2one(
        'account.account', string='Notes Payable Account',
        help="Clearing account used when issuing checks before bank clearing.")
    notes_receivable_account_id = fields.Many2one(
        'account.account', string='Notes Receivable Account',
        help="Clearing account used when holding inbound checks in portfolio.")
    leaf_ids = fields.One2many('coa.check.leaf', 'checkbook_id', string='Check Leaves')
    total_leaves = fields.Integer(compute='_compute_leaf_stats', string='Total Checks')
    available_leaves = fields.Integer(compute='_compute_leaf_stats', string='Available')
    issued_leaves = fields.Integer(compute='_compute_leaf_stats', string='Issued / Used')
    next_available_number = fields.Char(
        compute='_compute_leaf_stats', string='Next Available #')
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    @api.constrains('start_number', 'end_number')
    def _check_range(self):
        for rec in self:
            if rec.start_number <= 0 or rec.end_number < rec.start_number:
                raise ValidationError(
                    _("End number must be greater than or equal to Start number (> 0)."))
            if (rec.end_number - rec.start_number + 1) > 1000:
                raise ValidationError(
                    _("A single checkbook cannot exceed 1,000 leaves at once."))

    @api.depends('leaf_ids.state')
    def _compute_leaf_stats(self):
        for rec in self:
            leaves = rec.leaf_ids
            rec.total_leaves = len(leaves)
            avail = leaves.filtered(lambda l: l.state == 'available')
            rec.available_leaves = len(avail)
            rec.issued_leaves = len(leaves.filtered(lambda l: l.state in ('issued', 'cashed')))
            rec.next_available_number = avail[:1].serial_number if avail else False

    def action_generate_leaves(self):
        for rec in self:
            if rec.leaf_ids:
                raise UserError(_("Check leaves have already been generated for this checkbook."))
            vals_list = []
            for num in range(rec.start_number, rec.end_number + 1):
                num_str = str(num).zfill(rec.padding) if rec.padding else str(num)
                serial = f"{rec.prefix or ''}{num_str}"
                vals_list.append({
                    'checkbook_id': rec.id,
                    'sequence_number': num,
                    'serial_number': serial,
                    'state': 'available',
                    'company_id': rec.company_id.id,
                })
            self.env['coa.check.leaf'].create(vals_list)


class CoaCheckLeaf(models.Model):
    _name = 'coa.check.leaf'
    _description = 'Checkbook Serial Leaf'
    _order = 'sequence_number asc'
    _rec_name = 'serial_number'

    checkbook_id = fields.Many2one(
        'coa.checkbook', string='Checkbook', required=True, ondelete='cascade')
    sequence_number = fields.Integer(string='Seq #', required=True)
    serial_number = fields.Char(string='Check Serial #', required=True)
    state = fields.Selection(
        [('available', 'Available'),
         ('issued', 'Issued'),
         ('cashed', 'Cashed'),
         ('cancelled', 'Cancelled')],
        string='Status', default='available', required=True)
    check_id = fields.Many2one('coa.check', string='Linked Check', readonly=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company)

    def action_cancel_leaf(self):
        for rec in self:
            if rec.state == 'cashed':
                raise UserError(_("Cannot cancel an already cashed check leaf."))
            rec.state = 'cancelled'

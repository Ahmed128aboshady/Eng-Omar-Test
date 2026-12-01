# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FarmExpense(models.Model):
    _name = 'farm.expense'
    _description = 'Farm Care & Overhead Expense'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'))
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today,
        tracking=True)
    expense_category = fields.Selection(
        [('health', 'Vet / Sonogram / Shearing'),
         ('labor', 'Farm Labor / Caretakers'),
         ('overhead', 'Electricity / Farm Rent / Utilities'),
         ('other', 'Other Care Expense')],
        string='Category', required=True, default='health', tracking=True)
    target_type = fields.Selection(
        [('animal', 'Specific Animal'),
         ('herd', 'Entire Herd'),
         ('location', 'Pen / Location')],
        string='Allocate To', required=True, default='herd')
    animal_id = fields.Many2one(
        'farm.animal', string='Animal', ondelete='cascade')
    herd_id = fields.Many2one(
        'farm.herd', string='Herd', ondelete='set null')
    location_id = fields.Many2one(
        'stock.location', string='Pen',
        domain="[('usage', '=', 'internal')]")
    partner_id = fields.Many2one('res.partner', string='Vet / Vendor / Worker')
    description = fields.Char(string='Description', required=True)
    amount = fields.Monetary(
        string='Total Amount', required=True, currency_field='currency_id')
    allocated_count = fields.Integer(string='Heads Allocated', readonly=True)
    cost_per_head = fields.Monetary(
        string='Cost / Head', compute='_compute_cost_per_head',
        currency_field='currency_id')
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Allocated')],
        string='Status', default='draft', required=True, tracking=True)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    @api.depends('amount', 'allocated_count')
    def _compute_cost_per_head(self):
        for rec in self:
            rec.cost_per_head = (
                rec.amount / rec.allocated_count
                if rec.allocated_count else 0.0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'farm.expense') or _('New')
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if rec.state == 'done':
                continue
            if rec.amount <= 0:
                raise UserError(_("Amount must be greater than zero."))
            if rec.target_type == 'animal':
                targets = rec.animal_id
            elif rec.target_type == 'herd':
                targets = self.env['farm.animal'].search([
                    ('herd_id', '=', rec.herd_id.id),
                    ('company_id', '=', rec.company_id.id),
                    ('state', 'not in', ('sold', 'slaughtered', 'dead')),
                ])
            else:
                targets = self.env['farm.animal'].search([
                    ('location_id', '=', rec.location_id.id),
                    ('company_id', '=', rec.company_id.id),
                    ('state', 'not in', ('sold', 'slaughtered', 'dead')),
                ])
            if not targets:
                raise UserError(_("No active animals found for the selected target."))

            per_head = rec.amount / len(targets)
            desc = f"{rec.name}: {rec.description}"
            for animal in targets:
                animal._post_analytic_cost_line(
                    rec.expense_category, desc, per_head, date=rec.date)
            rec.allocated_count = len(targets)
            rec.state = 'done'

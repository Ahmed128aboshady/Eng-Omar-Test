# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CoaCheckPortfolio(models.Model):
    _name = 'coa.check.portfolio'
    _description = 'Check Portfolio (حافظة شيكات)'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(
        string='Portfolio Ref', required=True, copy=False,
        default=lambda self: _('New'))
    portfolio_type = fields.Selection(
        [('inbound', 'Inbound Portfolio (حافظة قبض)'),
         ('outbound', 'Outbound Portfolio (حافظة صرف)')],
        string='Portfolio Type', required=True, default='inbound', tracking=True)
    date = fields.Date(
        string='Portfolio Date', required=True, default=fields.Date.context_today,
        tracking=True)
    journal_id = fields.Many2one(
        'account.journal', string='Bank Journal', required=True,
        domain="[('type', '=', 'bank'), ('company_id', '=', company_id)]")
    check_ids = fields.One2many(
        'coa.check', 'portfolio_id', string='Checks')
    check_count = fields.Integer(compute='_compute_totals', string='Checks Count')
    total_amount = fields.Monetary(
        compute='_compute_totals', string='Total Amount',
        currency_field='currency_id', store=True)
    state = fields.Selection(
        [('draft', 'Draft'),
         ('in_portfolio', 'In Portfolio'),
         ('submitted', 'Submitted / Under Collection'),
         ('done', 'Cleared / Done')],
        string='Status', default='draft', required=True, tracking=True)
    note = fields.Text(string='Notes')
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company)

    @api.depends('check_ids.amount')
    def _compute_totals(self):
        for rec in self:
            rec.check_count = len(rec.check_ids)
            rec.total_amount = sum(rec.check_ids.mapped('amount'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                ptype = vals.get('portfolio_type', 'inbound')
                code = 'coa.check.portfolio.in' if ptype == 'inbound' else 'coa.check.portfolio.out'
                vals['name'] = self.env['ir.sequence'].next_by_code(code) or _('New')
        return super().create(vals_list)

    def action_confirm_portfolio(self):
        for rec in self:
            if not rec.check_ids:
                raise UserError(_("Add at least one check to the portfolio."))
            for chk in rec.check_ids.filtered(lambda c: c.state == 'draft'):
                chk.action_receive_in_portfolio()
            rec.state = 'in_portfolio'

    def action_submit_bank(self):
        for rec in self:
            for chk in rec.check_ids.filtered(lambda c: c.state == 'in_portfolio'):
                if chk.direction == 'inbound':
                    chk.action_send_to_collection()
            rec.state = 'submitted'

    def action_clear_all(self):
        for rec in self:
            for chk in rec.check_ids:
                if chk.direction == 'inbound' and chk.state in ('in_portfolio', 'under_collection'):
                    chk.action_collect()
                elif chk.direction == 'outbound' and chk.state == 'in_portfolio':
                    chk.action_pay_check()
            rec.state = 'done'

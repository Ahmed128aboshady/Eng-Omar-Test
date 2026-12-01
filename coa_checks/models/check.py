# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CoaCheck(models.Model):
    _name = 'coa.check'
    _description = 'Bank Check'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'due_date asc, id desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'))
    direction = fields.Selection(
        [('inbound', 'Inbound (Receivable / قبض)'),
         ('outbound', 'Outbound (Payable / صرف)')],
        string='Type', required=True, default='inbound', tracking=True)
    portfolio_id = fields.Many2one(
        'coa.check.portfolio', string='Portfolio (الحافظة)', ondelete='set null')
    journal_id = fields.Many2one(
        'account.journal', string='Bank Journal', required=True,
        domain="[('type', '=', 'bank'), ('company_id', '=', company_id)]")
    checkbook_id = fields.Many2one(
        'coa.checkbook', string='Checkbook',
        domain="[('company_id', '=', company_id)]")
    leaf_id = fields.Many2one(
        'coa.check.leaf', string='Check Serial Leaf',
        domain="[('checkbook_id', '=', checkbook_id), ('state', '=', 'available')]")
    check_number = fields.Char(string='Check Number', required=True, tracking=True)
    bank_name = fields.Char(string='Issuer Bank')
    partner_id = fields.Many2one(
        'res.partner', string='Partner (Customer/Vendor)', required=True, tracking=True)
    issue_date = fields.Date(
        string='Issue Date', required=True, default=fields.Date.context_today)
    due_date = fields.Date(
        string='Due Date (تاريخ الاستحقاق)', required=True,
        default=fields.Date.context_today, tracking=True)
    amount = fields.Monetary(
        string='Amount', required=True, currency_field='currency_id', tracking=True)
    analytic_distribution = fields.Json(string='Analytic Distribution')
    analytic_precision = fields.Integer(
        default=lambda self: self.env['decimal.precision'].precision_get('Percentage Analytic'))
    memo = fields.Char(string='Memo / Description')
    state = fields.Selection(
        [('draft', 'Draft'),
         ('in_portfolio', 'In Portfolio (في الحافظة)'),
         ('under_collection', 'Under Collection (تحت التحصيل)'),
         ('collected', 'Collected (محصل)'),
         ('paid', 'Cleared / Paid (مصروف)'),
         ('bounced', 'Bounced (مرتد)'),
         ('cancelled', 'Cancelled')],
        string='Status', default='draft', required=True, tracking=True)
    move_ids = fields.Many2many(
        'account.move', string='Journal Entries', readonly=True, copy=False)
    move_count = fields.Integer(compute='_compute_move_count')
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company)

    def _compute_move_count(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)

    @api.onchange('portfolio_id')
    def _onchange_portfolio(self):
        if self.portfolio_id:
            self.direction = self.portfolio_id.portfolio_type
            if self.portfolio_id.journal_id:
                self.journal_id = self.portfolio_id.journal_id

    @api.onchange('checkbook_id')
    def _onchange_checkbook(self):
        if self.checkbook_id:
            self.journal_id = self.checkbook_id.journal_id
            avail = self.checkbook_id.leaf_ids.filtered(
                lambda l: l.state == 'available')
            if avail:
                self.leaf_id = avail[0]
                self.check_number = avail[0].serial_number

    @api.onchange('leaf_id')
    def _onchange_leaf(self):
        if self.leaf_id:
            self.check_number = self.leaf_id.serial_number

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'coa.check') or _('New')
            if vals.get('leaf_id') and not vals.get('check_number'):
                leaf = self.env['coa.check.leaf'].browse(vals['leaf_id'])
                vals['check_number'] = leaf.serial_number
        checks = super().create(vals_list)
        for chk in checks:
            if chk.leaf_id:
                chk.leaf_id.write({'state': 'issued', 'check_id': chk.id})
        return checks

    def _get_misc_journal(self):
        self.ensure_one()
        j = self.env['account.journal'].search([
            ('type', '=', 'general'),
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        return j or self.journal_id

    def _get_clearing_account(self):
        self.ensure_one()
        if self.direction == 'inbound':
            if self.checkbook_id and self.checkbook_id.notes_receivable_account_id:
                return self.checkbook_id.notes_receivable_account_id
            acc = self.env['account.account'].search([
                ('company_ids', 'in', [self.company_id.id]),
                ('account_type', 'in', ('asset_current', 'asset_cash')),
                ('reconcile', '=', False),
            ], limit=1)
        else:
            if self.checkbook_id and self.checkbook_id.notes_payable_account_id:
                return self.checkbook_id.notes_payable_account_id
            acc = self.env['account.account'].search([
                ('company_ids', 'in', [self.company_id.id]),
                ('account_type', 'in', ('liability_current',)),
                ('reconcile', '=', False),
            ], limit=1)
        return acc or self.journal_id.default_account_id

    def _get_partner_account(self):
        self.ensure_one()
        partner = self.partner_id.with_company(self.company_id)
        if self.direction == 'inbound':
            return partner.property_account_receivable_id
        return partner.property_account_payable_id

    def _create_check_move(self, debit_account, credit_account, ref_label, partner=False):
        self.ensure_one()
        if not debit_account or not credit_account:
            return False
        journal = self._get_misc_journal()
        move = self.env['account.move'].create({
            'journal_id': journal.id,
            'date': fields.Date.context_today(self),
            'ref': f"{self.name} ({self.check_number}) - {ref_label}",
            'company_id': self.company_id.id,
            'line_ids': [
                (0, 0, {
                    'account_id': debit_account.id,
                    'partner_id': partner.id if partner else False,
                    'name': f"{ref_label}: {self.check_number}",
                    'debit': self.amount,
                    'credit': 0.0,
                    'analytic_distribution': self.analytic_distribution or False,
                }),
                (0, 0, {
                    'account_id': credit_account.id,
                    'partner_id': partner.id if partner else False,
                    'name': f"{ref_label}: {self.check_number}",
                    'debit': 0.0,
                    'credit': self.amount,
                    'analytic_distribution': self.analytic_distribution or False,
                }),
            ],
        })
        move.action_post()
        self.move_ids = [(4, move.id)]
        return move

    def action_receive_in_portfolio(self):
        for rec in self:
            if rec.state != 'draft':
                continue
            if rec.amount <= 0:
                raise UserError(_("Check amount must be greater than zero."))
            clearing = rec._get_clearing_account()
            partner_acc = rec._get_partner_account()
            if rec.direction == 'inbound':
                rec._create_check_move(
                    clearing, partner_acc, _("Check Received in Portfolio"), partner=rec.partner_id)
            else:
                if rec.leaf_id and rec.leaf_id.state == 'available':
                    rec.leaf_id.write({'state': 'issued', 'check_id': rec.id})
                rec._create_check_move(
                    partner_acc, clearing, _("Check Issued in Portfolio"), partner=rec.partner_id)
            rec.state = 'in_portfolio'

    def action_send_to_collection(self):
        for rec in self:
            if rec.direction != 'inbound' or rec.state != 'in_portfolio':
                raise UserError(_("Only inbound checks in portfolio can be sent for collection."))
            rec.state = 'under_collection'

    def action_collect(self):
        for rec in self:
            if rec.direction != 'inbound' or rec.state not in ('in_portfolio', 'under_collection'):
                raise UserError(_("Check must be in portfolio or under collection."))
            bank_acc = rec.journal_id.default_account_id
            clearing = rec._get_clearing_account()
            rec._create_check_move(
                bank_acc, clearing, _("Check Collected in Bank"), partner=rec.partner_id)
            rec.state = 'collected'

    def action_bounce(self):
        for rec in self:
            if rec.direction != 'inbound' or rec.state not in ('in_portfolio', 'under_collection'):
                raise UserError(_("Only uncollected inbound checks can be marked bounced."))
            clearing = rec._get_clearing_account()
            partner_acc = rec._get_partner_account()
            rec._create_check_move(
                partner_acc, clearing, _("Check Bounced / Returned"), partner=rec.partner_id)
            rec.state = 'bounced'

    def action_pay_check(self):
        for rec in self:
            if rec.direction != 'outbound' or rec.state != 'in_portfolio':
                raise UserError(_("Only outbound checks in portfolio can be cleared."))
            bank_acc = rec.journal_id.default_account_id
            clearing = rec._get_clearing_account()
            rec._create_check_move(
                clearing, bank_acc, _("Outbound Check Cleared in Bank"), partner=rec.partner_id)
            if rec.leaf_id:
                rec.leaf_id.state = 'cashed'
            rec.state = 'paid'

    def action_cancel(self):
        for rec in self:
            if rec.state in ('collected', 'paid'):
                raise UserError(_("Cannot cancel a cleared check."))
            if rec.leaf_id:
                rec.leaf_id.state = 'cancelled'
            rec.state = 'cancelled'

    def action_view_moves(self):
        self.ensure_one()
        return {
            'name': _('Journal Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.move_ids.ids)],
        }

# -*- coding: utf-8 -*-
from odoo import api, fields, models


class FarmHerd(models.Model):
    _name = 'farm.herd'
    _description = 'Herd / Group'

    name = fields.Char(string='Herd', required=True)
    code = fields.Char(string='Code')
    location_id = fields.Many2one(
        'stock.location', string='Location',
        domain="[('usage', '=', 'internal')]")
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        readonly=True, copy=False)
    animal_ids = fields.One2many('farm.animal', 'herd_id', string='Animals')
    animal_count = fields.Integer(
        compute='_compute_animal_count', string='Animals')
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)
    active = fields.Boolean(default=True)

    def _compute_animal_count(self):
        for herd in self:
            herd.animal_count = len(herd.animal_ids)

    def _get_or_create_plan(self):
        company = self.company_id or self.env.company
        plan = company.farm_analytic_plan_id
        if not plan:
            plan = self.env['account.analytic.plan'].search(
                [('name', '=', 'Farm')], limit=1)
            if not plan:
                plan = self.env['account.analytic.plan'].create(
                    {'name': 'Farm'})
            company.farm_analytic_plan_id = plan.id
        return plan

    def _ensure_analytic_account(self):
        self.ensure_one()
        if self.analytic_account_id:
            return self.analytic_account_id
        plan = self._get_or_create_plan()
        account = self.env['account.analytic.account'].create({
            'name': self.name,
            'plan_id': plan.id,
            'company_id': (self.company_id or self.env.company).id,
        })
        self.analytic_account_id = account.id
        return account

    @api.model_create_multi
    def create(self, vals_list):
        herds = super().create(vals_list)
        for herd in herds:
            herd._ensure_analytic_account()
        return herds

# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    farm_analytic_plan_id = fields.Many2one(
        'account.analytic.plan', string='Farm Analytic Plan')
    farm_feed_expense_account_id = fields.Many2one(
        'account.account', string='Feeding Cost Account')
    farm_production_income_account_id = fields.Many2one(
        'account.account', string='Production Income Account')
    farm_livestock_asset_account_id = fields.Many2one(
        'account.account', string='Livestock Asset Account')
    farm_journal_id = fields.Many2one(
        'account.journal', string='Farm Journal')
    farm_loss_location_id = fields.Many2one(
        'stock.location', string='Feed/Medicine Loss Location',
        domain="[('usage', '!=', 'view')]",
        help="Location where consumed feed/medicine is sent.")
    farm_landed_cost_product_id = fields.Many2one(
        'product.product', string='Landed Cost Service Product',
        domain="[('type', '=', 'service')]",
        help="Service product used for capitalizing feed/medicine costs "
             "onto animal stock value via Landed Cost.")


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    farm_analytic_plan_id = fields.Many2one(
        related='company_id.farm_analytic_plan_id', readonly=False)
    farm_feed_expense_account_id = fields.Many2one(
        related='company_id.farm_feed_expense_account_id', readonly=False)
    farm_production_income_account_id = fields.Many2one(
        related='company_id.farm_production_income_account_id', readonly=False)
    farm_livestock_asset_account_id = fields.Many2one(
        related='company_id.farm_livestock_asset_account_id', readonly=False)
    farm_journal_id = fields.Many2one(
        related='company_id.farm_journal_id', readonly=False)
    farm_loss_location_id = fields.Many2one(
        related='company_id.farm_loss_location_id', readonly=False)
    farm_landed_cost_product_id = fields.Many2one(
        related='company_id.farm_landed_cost_product_id', readonly=False)

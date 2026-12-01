# -*- coding: utf-8 -*-
from odoo import fields, models, tools


class FarmAnimalProfitReport(models.Model):
    _name = 'farm.animal.profit.report'
    _description = 'Animal Profitability Report'
    _auto = False
    _rec_name = 'animal_id'
    _order = 'profit desc'

    animal_id = fields.Many2one('farm.animal', string='Animal', readonly=True)
    species_id = fields.Many2one(
        'farm.species', string='Species', readonly=True)
    breed_id = fields.Many2one('farm.breed', string='Breed', readonly=True)
    herd_id = fields.Many2one('farm.herd', string='Herd', readonly=True)
    state = fields.Selection(
        [('newborn', 'Newborn'), ('growing', 'Growing'),
         ('productive', 'Productive'), ('pregnant', 'Pregnant'),
         ('sold', 'Sold'), ('slaughtered', 'Slaughtered'),
         ('dead', 'Dead')],
        string='Status', readonly=True)
    acquisition_cost = fields.Float(
        string='Acquisition Cost', readonly=True)
    feed_cost = fields.Float(string='Feed Cost', readonly=True)
    health_cost = fields.Float(string='Health & Vet Cost', readonly=True)
    care_expense_cost = fields.Float(string='Labor & Overhead', readonly=True)
    capitalized_cost = fields.Float(
        string='Capitalized Cost', readonly=True)
    total_cost = fields.Float(string='Total Cost', readonly=True)
    sale_value = fields.Float(string='Live Sale Value', readonly=True)
    slaughter_value = fields.Float(
        string='Slaughter Value', readonly=True)
    total_revenue = fields.Float(string='Total Revenue', readonly=True)
    profit = fields.Float(string='Profit / Loss', readonly=True)
    company_id = fields.Many2one(
        'res.company', string='Company', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT
                    a.id AS id,
                    a.id AS animal_id,
                    a.species_id,
                    a.breed_id,
                    a.herd_id,
                    a.state,
                    a.company_id,
                    COALESCE(a.acquisition_cost, 0) AS acquisition_cost,
                    COALESCE(a.feed_cost, 0) AS feed_cost,
                    COALESCE(a.health_cost, 0) AS health_cost,
                    COALESCE(a.care_expense_cost, 0) AS care_expense_cost,
                    COALESCE(a.capitalized_cost, 0) AS capitalized_cost,
                    COALESCE(a.acquisition_cost, 0)
                        + COALESCE(a.capitalized_cost, 0) AS total_cost,
                    COALESCE(a.sale_price, 0) AS sale_value,
                    COALESCE(slg.slg_value, 0) AS slaughter_value,
                    COALESCE(a.sale_price, 0)
                        + COALESCE(slg.slg_value, 0) AS total_revenue,
                    (COALESCE(a.sale_price, 0) + COALESCE(slg.slg_value, 0))
                        - (COALESCE(a.acquisition_cost, 0)
                           + COALESCE(a.capitalized_cost, 0)) AS profit
                FROM farm_animal a
                LEFT JOIN (
                    SELECT s.animal_id, SUM(o.value) AS slg_value
                    FROM farm_slaughter s
                    JOIN farm_slaughter_output o ON o.slaughter_id = s.id
                    WHERE s.state = 'done'
                    GROUP BY s.animal_id
                ) slg ON slg.animal_id = a.id
            )
        """ % self._table)

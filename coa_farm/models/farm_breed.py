# -*- coding: utf-8 -*-
from odoo import fields, models


class FarmSpecies(models.Model):
    _name = 'farm.species'
    _description = 'Animal Species'

    name = fields.Char(string='Species', required=True, translate=True)
    code = fields.Char(string='Code')
    gestation_days = fields.Integer(
        string='Gestation Period (days)',
        help="Average gestation period for this species.")
    active = fields.Boolean(default=True)


class FarmBreed(models.Model):
    _name = 'farm.breed'
    _description = 'Animal Breed'

    name = fields.Char(string='Breed', required=True, translate=True)
    species_id = fields.Many2one(
        'farm.species', string='Species', required=True, ondelete='restrict')
    code = fields.Char(string='Code')
    note = fields.Text(string='Notes')
    active = fields.Boolean(default=True)

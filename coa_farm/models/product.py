# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_farm_animal = fields.Boolean(
        string='Is a Farm Animal',
        help="Mark this product as a farm animal for livestock tracking.")


class ProductProduct(models.Model):
    _inherit = 'product.product'

    is_farm_animal = fields.Boolean(
        related='product_tmpl_id.is_farm_animal', store=True, readonly=False)

# -*- coding: utf-8 -*-
from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        res = super().button_validate()
        # After validation, check if any batch is linked via PO
        for picking in self:
            if picking.picking_type_code != 'incoming':
                continue
            po = picking.purchase_id or (
                picking.move_ids.mapped('purchase_line_id.order_id')[:1])
            if not po:
                continue
            batches = self.env['farm.batch'].search([
                ('purchase_order_id', '=', po.id),
                ('state', '=', 'po_created'),
            ])
            for batch in batches:
                batch.action_generate_animals()
        return res

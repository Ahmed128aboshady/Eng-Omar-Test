# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FarmProduction(models.Model):
    _name = 'farm.production'
    _description = 'Periodic Production (Milk/Products)'
    _inherit = ['mail.thread']
    _order = 'date desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'))
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today,
        tracking=True)
    animal_id = fields.Many2one(
        'farm.animal', string='Animal', ondelete='set null')
    location_id = fields.Many2one(
        'stock.location', string='Pen',
        domain="[('usage', '=', 'internal')]")
    product_id = fields.Many2one(
        'product.product', string='Product', required=True,
        help="Output product (milk, eggs, wool...).")
    quantity = fields.Float(string='Quantity', required=True)
    uom_id = fields.Many2one(
        'uom.uom', string='Unit', related='product_id.uom_id', readonly=True)
    dest_location_id = fields.Many2one(
        'stock.location', string='Storage Location',
        domain="[('usage', '=', 'internal')]")
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Confirmed')],
        string='Status', default='draft', required=True, tracking=True)
    stock_move_id = fields.Many2one(
        'stock.move', string='Stock Move', readonly=True, copy=False)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'farm.production') or _('New')
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if rec.state == 'done':
                continue
            if rec.quantity <= 0:
                raise UserError(_("Quantity must be greater than zero."))
            rec._create_production_receipt()
            rec.state = 'done'

    def _create_production_receipt(self):
        self.ensure_one()
        dest = self.dest_location_id or self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)], limit=1).lot_stock_id
        prod_location = self.env['stock.location'].search(
            [('usage', '=', 'production'),
             ('company_id', 'in', (self.company_id.id, False))], limit=1)
        if not prod_location:
            raise UserError(_("No production location defined."))
        move = self.env['stock.move'].create({
            'description_picking': _('Production: %s', self.name),
            'product_id': self.product_id.id,
            'product_uom_qty': self.quantity,
            'product_uom': self.product_id.uom_id.id,
            'location_id': prod_location.id,
            'location_dest_id': dest.id,
            'company_id': self.company_id.id,
        })
        move._action_confirm()
        move._action_assign()
        move.move_line_ids.quantity = self.quantity
        move.picked = True
        move._action_done()
        self.stock_move_id = move.id

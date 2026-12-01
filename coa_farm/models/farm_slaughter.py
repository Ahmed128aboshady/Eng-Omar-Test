# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FarmSlaughter(models.Model):
    _name = 'farm.slaughter'
    _description = 'Slaughter Operation'
    _inherit = ['mail.thread']
    _order = 'date desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'))
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today,
        tracking=True)
    animal_id = fields.Many2one(
        'farm.animal', string='Animal', required=True, ondelete='restrict',
        domain="[('state', 'not in', ('slaughtered', 'sold', 'dead'))]",
        tracking=True)
    animal_cost = fields.Monetary(
        string='Animal Cost', related='animal_id.total_cost',
        currency_field='currency_id')
    output_ids = fields.One2many(
        'farm.slaughter.output', 'slaughter_id', string='Output Products')
    dest_location_id = fields.Many2one(
        'stock.location', string='Storage Location',
        domain="[('usage', '=', 'internal')]")
    production_id = fields.Many2one(
        'mrp.production', string='Manufacturing Order',
        readonly=True, copy=False)
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Confirmed')],
        string='Status', default='draft', required=True, tracking=True)
    total_output_value = fields.Monetary(
        string='Total Output Value', compute='_compute_output_value',
        store=True, currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    @api.depends('output_ids.value')
    def _compute_output_value(self):
        for rec in self:
            rec.total_output_value = sum(rec.output_ids.mapped('value'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'farm.slaughter') or _('New')
        return super().create(vals_list)

    def action_distribute_cost(self):
        """Distribute animal cost to outputs by market value ratio."""
        self.ensure_one()
        total_market = sum(
            o.market_value * o.quantity for o in self.output_ids)
        if total_market <= 0:
            raise UserError(
                _("Set market values on output products first."))
        cost = self.animal_cost or 0.0
        for out in self.output_ids:
            line_market = out.market_value * out.quantity
            out.cost_share = cost * (line_market / total_market)

    def action_confirm(self):
        """Confirm slaughter: creates stock moves for output products."""
        self.ensure_one()
        if self.state == 'done':
            return
        if not self.output_ids:
            raise UserError(_("Add output products first."))

        dest = self.dest_location_id or self.env['stock.warehouse'].search(
            [('company_id', '=', self.company_id.id)], limit=1).lot_stock_id
        prod_location = self.env['stock.location'].search(
            [('usage', '=', 'production'),
             ('company_id', 'in', (self.company_id.id, False))], limit=1)
        if not prod_location:
            raise UserError(_("No production location defined."))

        for out in self.output_ids:
            if out.quantity <= 0:
                continue
            move = self.env['stock.move'].create({
                'description_picking': _('Slaughter: %(ref)s - %(prod)s',
                          ref=self.name, prod=out.product_id.display_name),
                'product_id': out.product_id.id,
                'product_uom_qty': out.quantity,
                'product_uom': out.product_id.uom_id.id,
                'location_id': prod_location.id,
                'location_dest_id': dest.id,
                'company_id': self.company_id.id,
            })
            move._action_confirm()
            move._action_assign()
            move.move_line_ids.quantity = out.quantity
            move.picked = True
            move._action_done()
            out.stock_move_id = move.id

        self.animal_id.state = 'slaughtered'
        self.animal_id.active = False
        self.state = 'done'


class FarmSlaughterOutput(models.Model):
    _name = 'farm.slaughter.output'
    _description = 'Slaughter Output Product'

    slaughter_id = fields.Many2one(
        'farm.slaughter', string='Slaughter', required=True,
        ondelete='cascade')
    product_id = fields.Many2one(
        'product.product', string='Product', required=True)
    quantity = fields.Float(string='Quantity', required=True, default=1.0)
    uom_id = fields.Many2one(
        'uom.uom', related='product_id.uom_id', string='Unit', readonly=True)
    market_value = fields.Monetary(
        string='Market Value/Unit', currency_field='currency_id')
    cost_share = fields.Monetary(
        string='Cost Share', currency_field='currency_id', readonly=True)
    value = fields.Monetary(
        string='Value', compute='_compute_value', store=True,
        currency_field='currency_id')
    stock_move_id = fields.Many2one(
        'stock.move', string='Stock Move', readonly=True, copy=False)
    currency_id = fields.Many2one(related='slaughter_id.currency_id')

    @api.depends('market_value', 'quantity')
    def _compute_value(self):
        for rec in self:
            rec.value = (rec.market_value or 0.0) * (rec.quantity or 0.0)

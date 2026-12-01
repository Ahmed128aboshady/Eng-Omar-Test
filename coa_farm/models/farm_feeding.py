# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FarmFeeding(models.Model):
    _name = 'farm.feeding'
    _description = 'Feeding Record'
    _inherit = ['mail.thread']
    _order = 'date desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'))
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today,
        tracking=True)
    feeding_type = fields.Selection(
        [('animal', 'Specific Animal'), ('location', 'Pen/Group')],
        string='Feeding Type', default='animal', required=True)
    animal_id = fields.Many2one(
        'farm.animal', string='Animal', ondelete='cascade')
    location_id = fields.Many2one(
        'stock.location', string='Pen',
        domain="[('usage', '=', 'internal')]")
    feed_product_id = fields.Many2one(
        'product.product', string='Feed', required=True)
    quantity = fields.Float(string='Quantity', required=True)
    uom_id = fields.Many2one(
        'uom.uom', string='Unit',
        related='feed_product_id.uom_id', readonly=True)
    source_location_id = fields.Many2one(
        'stock.location', string='Source Location', required=True,
        domain="[('usage', '=', 'internal')]",
        help="Warehouse location to consume feed from.")
    loss_location_id = fields.Many2one(
        'stock.location', string='Loss Location',
        domain="[('usage', '!=', 'view')]",
        help="Where consumed feed goes. Defaults to settings.")
    cost = fields.Monetary(
        string='Cost', compute='_compute_cost', store=True,
        currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Confirmed')],
        string='Status', default='draft', required=True, tracking=True)
    stock_move_id = fields.Many2one(
        'stock.move', string='Stock Move', readonly=True, copy=False)
    landed_cost_id = fields.Many2one(
        'stock.landed.cost', string='Landed Cost', readonly=True, copy=False)
    allocated_animal_count = fields.Integer(
        string='Animals Allocated', readonly=True)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    @api.depends('feed_product_id', 'quantity')
    def _compute_cost(self):
        for rec in self:
            rec.cost = (rec.feed_product_id.standard_price or 0.0) * (
                rec.quantity or 0.0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'farm.feeding') or _('New')
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if rec.state == 'done':
                continue
            if rec.quantity <= 0:
                raise UserError(_("Quantity must be greater than zero."))
            rec._create_feed_consumption()
            rec._capitalize_cost_on_animals()
            rec.state = 'done'

    def _get_loss_location(self):
        self.ensure_one()
        loc = self.loss_location_id or self.company_id.farm_loss_location_id
        if not loc:
            loc = self.env['stock.location'].search(
                [('scrap_location', '=', True),
                 ('company_id', 'in', (self.company_id.id, False))],
                limit=1)
        if not loc:
            raise UserError(_("No loss location configured. "
                              "Set it in Farm settings."))
        return loc

    def _create_feed_consumption(self):
        """Consume feed from source location to loss location."""
        self.ensure_one()
        dest = self._get_loss_location()
        move = self.env['stock.move'].create({
            'description_picking': _('Feed: %s', self.name),
            'product_id': self.feed_product_id.id,
            'product_uom_qty': self.quantity,
            'product_uom': self.feed_product_id.uom_id.id,
            'location_id': self.source_location_id.id,
            'location_dest_id': dest.id,
            'company_id': self.company_id.id,
        })
        move._action_confirm()
        move._action_assign()
        if move.move_line_ids:
            move.move_line_ids.quantity = self.quantity
        else:
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'product_id': self.feed_product_id.id,
                'product_uom_id': self.feed_product_id.uom_id.id,
                'location_id': self.source_location_id.id,
                'location_dest_id': dest.id,
                'quantity': self.quantity,
                'company_id': self.company_id.id,
            })
        move.picked = True
        move._action_done()
        self.stock_move_id = move.id

    def _capitalize_cost_on_animals(self):
        """Allocate feed cost to single animal or equally across all active animals in pen."""
        self.ensure_one()
        if self.feeding_type == 'animal':
            targets = self.animal_id
        else:
            targets = self.env['farm.animal'].search([
                ('location_id', '=', self.location_id.id),
                ('company_id', '=', self.company_id.id),
                ('state', 'not in', ('sold', 'slaughtered', 'dead')),
            ])
        if not targets or not self.cost:
            return

        per_head = self.cost / len(targets)
        desc = _('Feed (%(ref)s): %(prod)s × %(qty).2f',
                 ref=self.name, prod=self.feed_product_id.display_name,
                 qty=self.quantity)
        for animal in targets:
            animal._post_analytic_cost_line('feed', desc, per_head, date=self.date)
        self.allocated_animal_count = len(targets)

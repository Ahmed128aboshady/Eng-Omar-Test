# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FarmHealth(models.Model):
    _name = 'farm.health'
    _description = 'Health / Medicine Record'
    _inherit = ['mail.thread']
    _order = 'date desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'))
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today,
        tracking=True)
    animal_id = fields.Many2one(
        'farm.animal', string='Animal', ondelete='cascade')
    herd_id = fields.Many2one('farm.herd', string='Herd')
    health_type = fields.Selection(
        [('vaccination', 'Vaccination'),
         ('treatment', 'Treatment'),
         ('checkup', 'Checkup / Sonogram')],
        string='Type', default='treatment', required=True)
    medicine_product_id = fields.Many2one(
        'product.product', string='Medicine/Vaccine')
    medicine_qty = fields.Float(string='Quantity', default=1.0)
    source_location_id = fields.Many2one(
        'stock.location', string='Source Location',
        domain="[('usage', '=', 'internal')]")
    loss_location_id = fields.Many2one(
        'stock.location', string='Loss Location',
        domain="[('usage', '!=', 'view')]")
    medicine_cost = fields.Monetary(
        string='Medicine Cost', compute='_compute_cost', store=True,
        currency_field='currency_id')
    extra_service_cost = fields.Monetary(
        string='Vet / Service Cost', currency_field='currency_id',
        help="Vet visit, ultrasound/sonogram, blood transfusion, etc.")
    total_cost = fields.Monetary(
        string='Total Health Cost', compute='_compute_cost', store=True,
        currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    diagnosis = fields.Text(string='Diagnosis / Notes')
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Confirmed')],
        string='Status', default='draft', required=True, tracking=True)
    stock_move_id = fields.Many2one(
        'stock.move', string='Stock Move', readonly=True, copy=False)
    landed_cost_id = fields.Many2one(
        'stock.landed.cost', string='Landed Cost', readonly=True, copy=False)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    @api.depends('medicine_product_id', 'medicine_qty', 'extra_service_cost')
    def _compute_cost(self):
        for rec in self:
            med_cost = (
                (rec.medicine_product_id.standard_price or 0.0)
                * (rec.medicine_qty or 0.0))
            rec.medicine_cost = med_cost
            rec.total_cost = med_cost + (rec.extra_service_cost or 0.0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'farm.health') or _('New')
        return super().create(vals_list)

    def action_confirm(self):
        for rec in self:
            if rec.state == 'done':
                continue
            if rec.medicine_product_id and rec.medicine_qty > 0:
                rec._consume_medicine()
            rec._allocate_health_cost()
            rec.state = 'done'

    def _consume_medicine(self):
        self.ensure_one()
        if not self.source_location_id:
            raise UserError(_("Select a source location for the medicine."))
        dest = (self.loss_location_id
                or self.company_id.farm_loss_location_id)
        if not dest:
            dest = self.env['stock.location'].search(
                [('scrap_location', '=', True),
                 ('company_id', 'in', (self.company_id.id, False))],
                limit=1)
        if not dest:
            raise UserError(_("No loss location configured."))
        move = self.env['stock.move'].create({
            'description_picking': _('Medicine: %s', self.name),
            'product_id': self.medicine_product_id.id,
            'product_uom_qty': self.medicine_qty,
            'product_uom': self.medicine_product_id.uom_id.id,
            'location_id': self.source_location_id.id,
            'location_dest_id': dest.id,
            'company_id': self.company_id.id,
        })
        move._action_confirm()
        move._action_assign()
        if move.move_line_ids:
            move.move_line_ids.quantity = self.medicine_qty
        else:
            self.env['stock.move.line'].create({
                'move_id': move.id,
                'product_id': self.medicine_product_id.id,
                'product_uom_id': self.medicine_product_id.uom_id.id,
                'location_id': self.source_location_id.id,
                'location_dest_id': dest.id,
                'quantity': self.medicine_qty,
                'company_id': self.company_id.id,
            })
        move.picked = True
        move._action_done()
        self.stock_move_id = move.id

    def _allocate_health_cost(self):
        self.ensure_one()
        if not self.total_cost:
            return
        if self.animal_id:
            targets = self.animal_id
        elif self.herd_id:
            targets = self.env['farm.animal'].search([
                ('herd_id', '=', self.herd_id.id),
                ('company_id', '=', self.company_id.id),
                ('state', 'not in', ('sold', 'slaughtered', 'dead')),
            ])
        else:
            return
        if not targets:
            return
        per_head = self.total_cost / len(targets)
        label = self.medicine_product_id.display_name if self.medicine_product_id else self.health_type
        desc = _('Health (%(ref)s): %(lbl)s', ref=self.name, lbl=label)
        for animal in targets:
            animal._post_analytic_cost_line('health', desc, per_head, date=self.date)

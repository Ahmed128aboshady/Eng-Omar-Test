# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class FarmBatch(models.Model):
    _name = 'farm.batch'
    _description = 'Animal Purchase Batch'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'purchase_date desc, name'

    name = fields.Char(
        string='Batch Reference', required=True, copy=False,
        default=lambda self: _('New'))
    purchase_date = fields.Date(
        string='Purchase Date', required=True,
        default=fields.Date.context_today, tracking=True)
    partner_id = fields.Many2one(
        'res.partner', string='Vendor / Market Buyer', tracking=True)
    species_id = fields.Many2one(
        'farm.species', string='Species', required=True,
        ondelete='restrict', tracking=True)
    breed_id = fields.Many2one(
        'farm.breed', string='Breed',
        domain="[('species_id', '=', species_id)]", ondelete='restrict')
    product_id = fields.Many2one(
        'product.product', string='Animal Product', required=True)
    herd_id = fields.Many2one('farm.herd', string='Destination Herd')
    default_gender = fields.Selection(
        [('male', 'Male'), ('female', 'Female')],
        string='Default Gender', default='male', required=True)
    tag_prefix = fields.Char(
        string='Tag Prefix',
        help="Optional prefix for generated ear tags, e.g. SHP- or CALF-.")
    purchase_source = fields.Selection(
        [('po', 'Purchase Order'),
         ('market_custody', 'Direct Market Purchase (Custody)')],
        string='Purchase Channel', default='market_custody', required=True)

    # ===== Quantities =====
    head_count = fields.Integer(
        string='Number of Heads', required=True, default=1)
    purchase_qty = fields.Float(
        string='Purchase Quantity', required=True,
        help="Quantity in purchase unit (e.g. 600 kg or heads).")
    purchase_uom_id = fields.Many2one(
        'uom.uom', string='Purchase Unit', required=True)
    total_weight_kg = fields.Float(
        string='Total Weight (kg)', compute='_compute_weights', store=True)
    avg_weight_per_head = fields.Float(
        string='Avg Weight/Head (kg)', compute='_compute_weights', store=True)

    # ===== Cost =====
    total_cost = fields.Monetary(
        string='Total Cost', required=True, currency_field='currency_id')
    unit_cost_per_head = fields.Monetary(
        string='Cost/Head', compute='_compute_unit_cost', store=True,
        currency_field='currency_id')
    accumulated_cost = fields.Monetary(
        string='Accumulated Cost', compute='_compute_accumulated_cost',
        store=True, currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)

    # ===== Links =====
    animal_ids = fields.One2many('farm.animal', 'batch_id', string='Animals')
    animal_count = fields.Integer(compute='_compute_animal_count')
    purchase_order_id = fields.Many2one(
        'purchase.order', string='Purchase Order', readonly=True, copy=False)
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        readonly=True, copy=False)
    state = fields.Selection(
        [('draft', 'Draft'),
         ('po_created', 'PO Created'),
         ('received', 'Received')],
        string='Status', default='draft', required=True, tracking=True)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    @api.depends('purchase_qty', 'purchase_uom_id', 'head_count')
    def _compute_weights(self):
        kg_uom = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        for batch in self:
            if batch.purchase_uom_id and kg_uom and batch.purchase_qty:
                try:
                    batch.total_weight_kg = batch.purchase_uom_id._compute_quantity(
                        batch.purchase_qty, kg_uom)
                except Exception:
                    batch.total_weight_kg = batch.purchase_qty or 0.0
            else:
                batch.total_weight_kg = batch.purchase_qty or 0.0
            if batch.head_count > 0:
                batch.avg_weight_per_head = (
                    batch.total_weight_kg / batch.head_count)
            else:
                batch.avg_weight_per_head = 0.0

    @api.depends('total_cost', 'head_count')
    def _compute_unit_cost(self):
        for batch in self:
            if batch.head_count > 0:
                batch.unit_cost_per_head = batch.total_cost / batch.head_count
            else:
                batch.unit_cost_per_head = 0.0

    def _compute_animal_count(self):
        for batch in self:
            batch.animal_count = len(batch.animal_ids)

    @api.depends('total_cost', 'animal_ids.capitalized_cost')
    def _compute_accumulated_cost(self):
        for batch in self:
            base = batch.total_cost or 0.0
            extra = sum(batch.animal_ids.mapped('capitalized_cost'))
            batch.accumulated_cost = base + extra

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'farm.batch') or _('New')
        return super().create(vals_list)

    def _ensure_analytic_account(self):
        self.ensure_one()
        if self.analytic_account_id:
            return self.analytic_account_id
        company = self.company_id or self.env.company
        plan = company.farm_analytic_plan_id
        if not plan:
            plan = self.env['account.analytic.plan'].search(
                [('name', '=', 'Farm')], limit=1)
            if not plan:
                plan = self.env['account.analytic.plan'].create({'name': 'Farm'})
            company.sudo().farm_analytic_plan_id = plan.id
        account = self.env['account.analytic.account'].create({
            'name': self.name,
            'plan_id': plan.id,
            'company_id': company.id,
        })
        self.analytic_account_id = account.id
        return account

    def action_create_po(self):
        """Create a draft Purchase Order for the batch."""
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_("A PO was already created for this batch."))
        if self.head_count <= 0:
            raise UserError(_("Number of heads must be greater than zero."))
        if not self.product_id.is_farm_animal:
            self.product_id.product_tmpl_id.sudo().write({'is_farm_animal': True})
        if not self.partner_id:
            raise UserError(_("Please select a vendor."))

        self._ensure_analytic_account()

        po = self.env['purchase.order'].create({
            'partner_id': self.partner_id.id,
            'date_order': self.purchase_date,
            'origin': self.name,
            'company_id': self.company_id.id,
            'order_line': [(0, 0, {
                'product_id': self.product_id.id,
                'product_qty': self.purchase_qty,
                'product_uom_id': self.purchase_uom_id.id,
                'price_unit': (self.total_cost / self.purchase_qty
                               if self.purchase_qty else 0.0),
                'name': _('Batch: %s', self.name),
            })],
        })
        self.purchase_order_id = po.id
        self.state = 'po_created'
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'purchase.order',
            'res_id': po.id,
            'view_mode': 'form',
        }

    def action_receive_direct(self):
        """Direct market custody receipt without formal vendor PO."""
        self.ensure_one()
        if self.state == 'received':
            raise UserError(_("Animals were already generated."))
        if self.head_count <= 0:
            raise UserError(_("Number of heads must be greater than zero."))
        if not self.product_id.is_farm_animal:
            self.product_id.product_tmpl_id.sudo().write({'is_farm_animal': True})
        self._ensure_analytic_account()
        self.action_generate_animals()

    def action_generate_animals(self):
        """Generate individual animal records (with auto analytic accounts) from this batch."""
        self.ensure_one()
        if self.state == 'received':
            raise UserError(_("Animals were already generated."))

        Animal = self.env['farm.animal']
        vals_list = []
        prefix = (self.tag_prefix or '').strip()
        for idx in range(1, self.head_count + 1):
            vals = {
                'species_id': self.species_id.id,
                'breed_id': self.breed_id.id if self.breed_id else False,
                'gender': self.default_gender or 'male',
                'product_id': self.product_id.id,
                'batch_id': self.id,
                'herd_id': self.herd_id.id if self.herd_id else False,
                'location_id': (self.herd_id.location_id.id
                                if self.herd_id and self.herd_id.location_id
                                else False),
                'acquisition_date': self.purchase_date,
                'acquisition_cost': self.unit_cost_per_head,
                'current_weight': self.avg_weight_per_head,
                'state': 'growing',
                'company_id': self.company_id.id,
            }
            if prefix:
                vals['tag_number'] = f"{prefix}{idx:03d}"
            vals_list.append(vals)

        animals = Animal.create(vals_list)
        if self.unit_cost_per_head:
            for animal in animals:
                if animal.analytic_account_id:
                    self.env['account.analytic.line'].sudo().create({
                        'name': _('Acquisition (%s)', self.name),
                        'account_id': animal.analytic_account_id.id,
                        'date': self.purchase_date,
                        'amount': -abs(self.unit_cost_per_head),
                        'company_id': self.company_id.id,
                    })
        self.state = 'received'

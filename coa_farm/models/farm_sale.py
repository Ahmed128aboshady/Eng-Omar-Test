# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    farm_animal_ids = fields.One2many(
        'farm.animal', 'sale_order_id', string='Sold Animals')
    farm_down_payment_note = fields.Char(
        string='Down Payment Note')

    def action_confirm(self):
        res = super().action_confirm()
        for order in self:
            animals = order.farm_animal_ids.filtered(
                lambda a: a.state not in ('sold', 'slaughtered', 'dead'))
            if animals:
                animals.write({'state': 'sold'})
        return res

    def action_cancel(self):
        res = super().action_cancel()
        for order in self:
            sold_animals = order.farm_animal_ids.filtered(
                lambda a: a.state == 'sold')
            if sold_animals:
                sold_animals.write({'state': 'growing'})
        return res


class FarmAnimalSaleWizard(models.TransientModel):
    _name = 'farm.animal.sale.wizard'
    _description = 'Sell Live Animals Wizard'

    partner_id = fields.Many2one(
        'res.partner', string='Customer', required=True)
    date_order = fields.Datetime(
        string='Order Date', required=True, default=fields.Datetime.now)
    margin_percent = fields.Float(
        string='Target Margin (%)', default=18.0,
        help="Markup % applied over each animal's Total Cost (e.g. 15% - 20%).")
    down_payment_amount = fields.Monetary(
        string='Down Payment Amount', currency_field='currency_id',
        help="Optional agreed advance payment from customer.")
    animal_ids = fields.Many2many(
        'farm.animal', string='Selected Animals',
        domain="[('state', 'not in', ('sold', 'slaughtered', 'dead'))]")
    line_ids = fields.One2many(
        'farm.animal.sale.wizard.line', 'wizard_id', string='Animals to Sell')
    total_cost = fields.Monetary(
        string='Total Cost', compute='_compute_totals',
        currency_field='currency_id')
    total_sale_price = fields.Monetary(
        string='Total Sale Price', compute='_compute_totals',
        currency_field='currency_id')
    total_profit = fields.Monetary(
        string='Expected Profit', compute='_compute_totals',
        currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        animal_ids = res.get('animal_ids')
        margin = res.get('margin_percent', 18.0)
        if animal_ids:
            # Handle [(6, 0, ids)] or list of ids
            ids = []
            for cmd in animal_ids:
                if isinstance(cmd, (list, tuple)) and len(cmd) == 3 and cmd[0] == 6:
                    ids.extend(cmd[2])
                elif isinstance(cmd, int):
                    ids.append(cmd)
            if ids:
                animals = self.env['farm.animal'].browse(ids)
                res['line_ids'] = [
                    (0, 0, {
                        'animal_id': a.id,
                        'sale_price': round((a.total_cost or 0.0) * (1.0 + margin / 100.0), 2),
                    })
                    for a in animals
                ]
        return res

    @api.onchange('animal_ids', 'margin_percent')
    def _onchange_animals_or_margin(self):
        margin = self.margin_percent or 0.0
        existing_by_animal = {l.animal_id.id: l for l in self.line_ids if l.animal_id}
        if self.animal_ids:
            new_lines = []
            for animal in self.animal_ids:
                price = round((animal.total_cost or 0.0) * (1.0 + margin / 100.0), 2)
                if animal.id in existing_by_animal:
                    existing_by_animal[animal.id].sale_price = price
                else:
                    new_lines.append((0, 0, {
                        'animal_id': animal.id,
                        'sale_price': price,
                    }))
            if new_lines:
                self.line_ids = new_lines
        else:
            for line in self.line_ids:
                line.sale_price = round(
                    (line.animal_id.total_cost or 0.0) * (1.0 + margin / 100.0), 2)

    @api.depends('line_ids.total_cost', 'line_ids.sale_price')
    def _compute_totals(self):
        for wiz in self:
            wiz.total_cost = sum(wiz.line_ids.mapped('total_cost'))
            wiz.total_sale_price = sum(wiz.line_ids.mapped('sale_price'))
            wiz.total_profit = wiz.total_sale_price - wiz.total_cost

    def action_create_sale_order(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(_("Add at least one animal to sell."))

        fallback_product = self.env['product.product'].search([
            ('is_farm_animal', '=', True),
            ('company_id', 'in', (self.company_id.id, False)),
        ], limit=1)

        order_lines = []
        for line in self.line_ids:
            animal = line.animal_id
            if animal.state in ('sold', 'slaughtered', 'dead'):
                raise UserError(_("Animal %s is already %s.", animal.display_name, animal.state))
            product = animal.product_id or fallback_product
            if not product:
                raise UserError(_(
                    "Animal %s has no linked Product. Set a Linked Product on the animal or mark a product as Farm Animal.",
                    animal.display_name))
            tag_label = f"[{animal.tag_number}] " if animal.tag_number else ""
            desc = _(
                "%(tag)s%(name)s (%(species)s) | Cost: %(cost).2f | Margin: %(margin).1f%%",
                tag=tag_label,
                name=animal.name,
                species=animal.species_id.name,
                cost=animal.total_cost or 0.0,
                margin=line.margin_pct,
            )
            order_lines.append((0, 0, {
                'product_id': product.id,
                'name': desc,
                'product_uom_qty': 1.0,
                'price_unit': line.sale_price,
                'analytic_distribution': animal._get_analytic_distribution() or False,
            }))

        note = False
        if self.down_payment_amount:
            note = _("Agreed Down Payment: %.2f %s") % (
                self.down_payment_amount, self.currency_id.name)

        so = self.env['sale.order'].create({
            'partner_id': self.partner_id.id,
            'date_order': self.date_order,
            'company_id': self.company_id.id,
            'farm_down_payment_note': note,
            'note': note or False,
            'order_line': order_lines,
        })

        for line in self.line_ids:
            line.animal_id.write({
                'sale_order_id': so.id,
                'sale_price': line.sale_price,
            })

        return {
            'name': _('Animal Sale Order'),
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': so.id,
            'view_mode': 'form',
        }


class FarmAnimalSaleWizardLine(models.TransientModel):
    _name = 'farm.animal.sale.wizard.line'
    _description = 'Sell Live Animal Line'

    wizard_id = fields.Many2one(
        'farm.animal.sale.wizard', required=True, ondelete='cascade')
    animal_id = fields.Many2one(
        'farm.animal', string='Animal', required=True,
        domain="[('state', 'not in', ('sold', 'slaughtered', 'dead'))]")
    tag_number = fields.Char(related='animal_id.tag_number', readonly=True)
    species_id = fields.Many2one(related='animal_id.species_id', readonly=True)
    current_weight = fields.Float(related='animal_id.current_weight', readonly=True)
    total_cost = fields.Monetary(
        related='animal_id.total_cost', currency_field='currency_id', readonly=True)
    sale_price = fields.Monetary(
        string='Sale Price', required=True, currency_field='currency_id')
    margin_pct = fields.Float(
        string='Margin %', compute='_compute_margin')
    currency_id = fields.Many2one(related='wizard_id.currency_id')

    @api.depends('total_cost', 'sale_price')
    def _compute_margin(self):
        for rec in self:
            if rec.total_cost:
                rec.margin_pct = ((rec.sale_price - rec.total_cost) / rec.total_cost) * 100.0
            else:
                rec.margin_pct = 0.0

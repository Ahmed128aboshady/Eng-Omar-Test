# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class FarmAnimal(models.Model):
    _name = 'farm.animal'
    _description = 'Animal'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'tag_number, name'

    name = fields.Char(
        string='Name/Number', required=True, copy=False,
        default=lambda self: _('New'), tracking=True)
    tag_number = fields.Char(
        string='Tag Number', copy=False, tracking=True)
    species_id = fields.Many2one(
        'farm.species', string='Species', required=True, tracking=True,
        ondelete='restrict')
    breed_id = fields.Many2one(
        'farm.breed', string='Breed', tracking=True,
        domain="[('species_id', '=', species_id)]", ondelete='restrict')
    gender = fields.Selection(
        [('male', 'Male'), ('female', 'Female')],
        string='Gender', required=True, default='female', tracking=True)
    birth_date = fields.Date(string='Birth Date', tracking=True)
    acquisition_date = fields.Date(string='Acquisition Date')
    state = fields.Selection(
        [('newborn', 'Newborn'),
         ('growing', 'Growing'),
         ('productive', 'Productive'),
         ('pregnant', 'Pregnant'),
         ('sold', 'Sold'),
         ('slaughtered', 'Slaughtered'),
         ('dead', 'Dead')],
        string='Status', default='growing', required=True, tracking=True)
    active = fields.Boolean(default=True)

    # ===== Lineage =====
    mother_id = fields.Many2one(
        'farm.animal', string='Mother', tracking=True,
        domain="[('gender', '=', 'female')]", ondelete='set null')
    father_id = fields.Many2one(
        'farm.animal', string='Father', tracking=True,
        domain="[('gender', '=', 'male')]", ondelete='set null')
    breeding_id = fields.Many2one(
        'farm.breeding', string='Breeding Cycle', ondelete='set null')
    offspring_ids = fields.One2many(
        'farm.animal', 'mother_id', string='Offspring')
    offspring_count = fields.Integer(
        compute='_compute_offspring_count', string='Offspring Count')

    # ===== Weight =====
    current_weight = fields.Float(string='Current Weight (kg)', tracking=True)
    weight_ids = fields.One2many(
        'farm.animal.weight', 'animal_id', string='Weight Log')

    # ===== Location & Herd =====
    location_id = fields.Many2one(
        'stock.location', string='Location/Pen',
        domain="[('usage', '=', 'internal')]")
    herd_id = fields.Many2one(
        'farm.herd', string='Herd', ondelete='set null')
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Analytic Account',
        readonly=True, copy=False)

    # ===== Product & Sale Link =====
    product_id = fields.Many2one(
        'product.product', string='Linked Product')
    batch_id = fields.Many2one(
        'farm.batch', string='Purchase Batch', ondelete='set null')
    sale_order_id = fields.Many2one(
        'sale.order', string='Sale Order', readonly=True, copy=False)
    sale_price = fields.Monetary(
        string='Sale Price', currency_field='currency_id', tracking=True)

    # ===== Cost =====
    acquisition_cost = fields.Monetary(
        string='Acquisition Cost', currency_field='currency_id')
    cost_line_ids = fields.One2many(
        'farm.animal.cost.line', 'animal_id', string='Cost Ledger')
    feed_cost = fields.Monetary(
        string='Feed Cost', compute='_compute_cost_breakdown', store=True,
        currency_field='currency_id')
    health_cost = fields.Monetary(
        string='Health & Vet Cost', compute='_compute_cost_breakdown',
        store=True, currency_field='currency_id')
    care_expense_cost = fields.Monetary(
        string='Labor & Overhead Cost', compute='_compute_cost_breakdown',
        store=True, currency_field='currency_id')
    capitalized_cost = fields.Monetary(
        string='Capitalized Cost (Feed+Care)',
        compute='_compute_cost_breakdown', store=True,
        currency_field='currency_id',
        help="Accumulated feed, medicine, vet, and care overhead allocated to this animal.")
    total_cost = fields.Monetary(
        string='Total Cost', compute='_compute_total_cost', store=True,
        currency_field='currency_id')
    profit = fields.Monetary(
        string='Sale Profit / Loss', compute='_compute_profit', store=True,
        currency_field='currency_id')
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    # ===== Related records =====
    feeding_ids = fields.One2many(
        'farm.feeding', 'animal_id', string='Feeding Records')
    health_ids = fields.One2many(
        'farm.health', 'animal_id', string='Health Records')
    production_ids = fields.One2many(
        'farm.production', 'animal_id', string='Production Records')

    @api.constrains('tag_number', 'company_id')
    def _check_unique_tag_number(self):
        for animal in self:
            if not animal.tag_number:
                continue
            dup = self.search([
                ('id', '!=', animal.id),
                ('tag_number', '=', animal.tag_number),
                ('company_id', '=', animal.company_id.id),
            ], limit=1)
            if dup:
                raise ValidationError(
                    _("Tag number '%s' must be unique per company.", animal.tag_number))

    @api.depends('offspring_ids')
    def _compute_offspring_count(self):
        for animal in self:
            animal.offspring_count = len(animal.offspring_ids)

    @api.depends('cost_line_ids.amount', 'cost_line_ids.cost_type')
    def _compute_cost_breakdown(self):
        for animal in self:
            feed = sum(animal.cost_line_ids.filtered(
                lambda l: l.cost_type == 'feed').mapped('amount'))
            health = sum(animal.cost_line_ids.filtered(
                lambda l: l.cost_type == 'health').mapped('amount'))
            care = sum(animal.cost_line_ids.filtered(
                lambda l: l.cost_type in ('labor', 'overhead', 'other')).mapped('amount'))
            animal.feed_cost = feed
            animal.health_cost = health
            animal.care_expense_cost = care
            animal.capitalized_cost = feed + health + care

    @api.depends('acquisition_cost', 'capitalized_cost')
    def _compute_total_cost(self):
        for animal in self:
            animal.total_cost = (
                (animal.acquisition_cost or 0.0)
                + (animal.capitalized_cost or 0.0))

    @api.depends('sale_price', 'total_cost', 'state')
    def _compute_profit(self):
        for animal in self:
            if animal.sale_price:
                animal.profit = animal.sale_price - (animal.total_cost or 0.0)
            else:
                animal.profit = 0.0

    @api.constrains('mother_id', 'father_id')
    def _check_parents(self):
        for animal in self:
            if animal.mother_id == animal:
                raise ValidationError(
                    _("An animal cannot be its own mother."))
            if animal.father_id == animal:
                raise ValidationError(
                    _("An animal cannot be its own father."))
            if animal.mother_id and animal.mother_id.gender != 'female':
                raise ValidationError(_("Mother must be female."))
            if animal.father_id and animal.father_id.gender != 'male':
                raise ValidationError(_("Father must be male."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'farm.animal') or _('New')
        animals = super().create(vals_list)
        for animal in animals:
            animal._ensure_analytic_account()
        return animals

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
        display_label = (
            '%s / %s' % (self.name, self.tag_number)
            if self.tag_number else self.name
        )
        account = self.env['account.analytic.account'].create({
            'name': display_label,
            'plan_id': plan.id,
            'company_id': company.id,
        })
        self.analytic_account_id = account.id
        return account

    def _get_analytic_distribution(self):
        """Returns analytic distribution dict: animal + herd (hierarchical)."""
        self.ensure_one()
        dist = {}
        if self.analytic_account_id:
            dist[str(self.analytic_account_id.id)] = 100.0
        elif self.herd_id and self.herd_id.analytic_account_id:
            dist[str(self.herd_id.analytic_account_id.id)] = 100.0
        return dist

    def _post_analytic_cost_line(self, cost_type, description, amount, date=None):
        """Record cost line on animal and create analytic item on animal cost center."""
        self.ensure_one()
        if not amount:
            return
        use_date = date or fields.Date.context_today(self)
        analytic_account = self._ensure_analytic_account()
        analytic_line = self.env['account.analytic.line'].sudo().create({
            'name': description,
            'account_id': analytic_account.id,
            'date': use_date,
            'amount': -abs(amount),
            'company_id': self.company_id.id,
        })
        self.env['farm.animal.cost.line'].create({
            'animal_id': self.id,
            'date': use_date,
            'cost_type': cost_type,
            'description': description,
            'amount': amount,
            'analytic_line_id': analytic_line.id,
        })

    def action_view_offspring(self):
        self.ensure_one()
        return {
            'name': _('Offspring'),
            'type': 'ir.actions.act_window',
            'res_model': 'farm.animal',
            'view_mode': 'list,form',
            'domain': [('mother_id', '=', self.id)],
            'context': {'default_mother_id': self.id},
        }

    def action_record_weight(self):
        self.ensure_one()
        return {
            'name': _('Record Weight'),
            'type': 'ir.actions.act_window',
            'res_model': 'farm.animal.weight',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_animal_id': self.id},
        }

    def action_open_sell_wizard(self):
        active_animals = self.filtered(
            lambda a: a.state not in ('sold', 'slaughtered', 'dead'))
        if not active_animals:
            raise ValidationError(
                _("Select at least one active unsold animal to sell."))
        return {
            'name': _('Sell Live Animals'),
            'type': 'ir.actions.act_window',
            'res_model': 'farm.animal.sale.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_animal_ids': [(6, 0, active_animals.ids)],
            },
        }


class FarmAnimalWeight(models.Model):
    _name = 'farm.animal.weight'
    _description = 'Animal Weight Log'
    _order = 'date desc'

    animal_id = fields.Many2one(
        'farm.animal', string='Animal', required=True, ondelete='cascade')
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today)
    weight = fields.Float(string='Weight (kg)', required=True)
    note = fields.Char(string='Note')

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            latest = self.search(
                [('animal_id', '=', rec.animal_id.id)],
                order='date desc', limit=1)
            if latest == rec:
                rec.animal_id.current_weight = rec.weight
        return records


class FarmAnimalCostLine(models.Model):
    _name = 'farm.animal.cost.line'
    _description = 'Animal Capitalized Cost Line'
    _order = 'date desc, id desc'

    animal_id = fields.Many2one(
        'farm.animal', string='Animal', required=True, ondelete='cascade')
    date = fields.Date(
        string='Date', required=True, default=fields.Date.context_today)
    cost_type = fields.Selection(
        [('feed', 'Feed'),
         ('health', 'Medicine / Vet'),
         ('labor', 'Labor'),
         ('overhead', 'Utilities / Rent / Overhead'),
         ('other', 'Other Care')],
        string='Cost Type', required=True, default='feed')
    description = fields.Char(string='Description', required=True)
    amount = fields.Monetary(
        string='Amount', required=True, currency_field='currency_id')
    analytic_line_id = fields.Many2one(
        'account.analytic.line', string='Analytic Line', readonly=True)
    currency_id = fields.Many2one(related='animal_id.currency_id')

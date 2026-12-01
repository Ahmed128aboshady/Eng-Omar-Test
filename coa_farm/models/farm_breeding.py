# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import timedelta


class FarmBreeding(models.Model):
    _name = 'farm.breeding'
    _description = 'Breeding Cycle'
    _inherit = ['mail.thread']
    _order = 'insemination_date desc'

    name = fields.Char(
        string='Reference', required=True, copy=False,
        default=lambda self: _('New'))
    mother_id = fields.Many2one(
        'farm.animal', string='Mother', required=True, tracking=True,
        domain="[('gender', '=', 'female')]", ondelete='restrict')
    father_id = fields.Many2one(
        'farm.animal', string='Father', tracking=True,
        domain="[('gender', '=', 'male')]", ondelete='set null')
    species_id = fields.Many2one(
        related='mother_id.species_id', store=True, string='Species')
    insemination_date = fields.Date(
        string='Insemination Date', required=True,
        default=fields.Date.context_today, tracking=True)
    expected_birth_date = fields.Date(
        string='Expected Birth Date',
        compute='_compute_expected_birth', store=True)
    actual_birth_date = fields.Date(
        string='Actual Birth Date', tracking=True)
    state = fields.Selection(
        [('inseminated', 'Inseminated'),
         ('confirmed', 'Pregnancy Confirmed'),
         ('born', 'Born'),
         ('failed', 'Failed')],
        string='Status', default='inseminated', required=True, tracking=True)
    offspring_count_actual = fields.Integer(
        string='Offspring Count', default=1)
    offspring_ids = fields.One2many(
        'farm.animal', 'breeding_id', string='Offspring')
    note = fields.Text(string='Notes')
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    @api.depends('insemination_date', 'mother_id.species_id.gestation_days')
    def _compute_expected_birth(self):
        for rec in self:
            days = rec.mother_id.species_id.gestation_days or 0
            if rec.insemination_date and days:
                rec.expected_birth_date = (
                    rec.insemination_date + timedelta(days=days))
            else:
                rec.expected_birth_date = False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'farm.breeding') or _('New')
        return super().create(vals_list)

    def action_confirm_pregnancy(self):
        for rec in self:
            rec.state = 'confirmed'
            rec.mother_id.state = 'pregnant'

    def action_mark_failed(self):
        for rec in self:
            rec.state = 'failed'
            if rec.mother_id.state == 'pregnant':
                rec.mother_id.state = 'productive'

    def action_register_birth(self):
        """Register birth: creates offspring as MRP production (no components)."""
        self.ensure_one()
        if self.state == 'born':
            raise UserError(_("Birth already registered for this cycle."))
        if not self.actual_birth_date:
            self.actual_birth_date = fields.Date.context_today(self)

        Animal = self.env['farm.animal']
        for _i in range(self.offspring_count_actual or 1):
            Animal.create({
                'species_id': self.mother_id.species_id.id,
                'breed_id': (self.mother_id.breed_id.id
                             if self.mother_id.breed_id else False),
                'gender': 'female',
                'birth_date': self.actual_birth_date,
                'mother_id': self.mother_id.id,
                'father_id': self.father_id.id if self.father_id else False,
                'breeding_id': self.id,
                'state': 'newborn',
                'location_id': (self.mother_id.location_id.id
                                if self.mother_id.location_id else False),
                'herd_id': (self.mother_id.herd_id.id
                            if self.mother_id.herd_id else False),
            })
        self.state = 'born'
        if self.mother_id.state == 'pregnant':
            self.mother_id.state = 'productive'
        return {
            'name': _('Offspring'),
            'type': 'ir.actions.act_window',
            'res_model': 'farm.animal',
            'view_mode': 'list,form',
            'domain': [('breeding_id', '=', self.id)],
        }

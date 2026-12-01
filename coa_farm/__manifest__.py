# -*- coding: utf-8 -*-
{
    'name': 'COA Farm & Livestock Management',
    'version': '20.0.4.0.0',
    'category': 'Manufacturing/Agriculture',
    'summary': 'Complete livestock farm management: batch purchase, auto analytic '
               'costing, pen feeding, health/care expenses, live sales, and profitability',
    'description': """
COA Farm & Livestock Management (Odoo 20)
=========================================
A complete livestock farm management system tailored for trading, fattening,
and breeding operations:

- **Animal Tracking**: Individual record per animal (tag, species, breed, weight, lineage, status).
- **Purchase Batches**: Buy animals in batches via Purchase Orders OR direct market custody.
- **Auto Analytic Cost Centers**: Automatically creates an Analytic Account per animal and per herd.
- **Pen & Individual Feeding**: Consume feed from stock and allocate cost to individual animals or entire pens.
- **Health & Care Expenses**: Track vaccines, vet visits, sonograms, shearing, labor, and farm overhead per animal or herd.
- **Live Animal Sales**: Create Sales Orders for selected animals at Cost + Target Margin (e.g. 15%-20%) with analytic tracking.
- **Breeding, Production & Slaughter**: Full lifecycle support when needed.
- **Profitability Reports**: Live sales & slaughter profitability per animal, herd, and species.
    """,
    'author': 'Community of Accounts (COA)',
    'website': 'https://www.communityofaccounts.com',
    'depends': [
        'stock',
        'mrp',
        'account',
        'stock_landed_costs',
        'purchase',
        'sale_management',
        'analytic',
    ],
    'data': [
        'security/farm_security.xml',
        'security/ir.model.access.csv',
        'data/farm_sequence.xml',
        'data/farm_data.xml',
        'views/farm_config_views.xml',
        'views/farm_herd_views.xml',
        'views/farm_animal_views.xml',
        'views/farm_batch_views.xml',
        'views/farm_breed_views.xml',
        'views/farm_breeding_views.xml',
        'views/farm_feeding_views.xml',
        'views/farm_health_views.xml',
        'views/farm_expense_views.xml',
        'views/farm_sale_views.xml',
        'views/farm_production_views.xml',
        'views/farm_slaughter_views.xml',
        'views/farm_report_views.xml',
        'views/farm_menus.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}

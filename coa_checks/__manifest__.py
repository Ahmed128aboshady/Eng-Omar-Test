# -*- coding: utf-8 -*-
{
    'name': 'COA Checkbook & Check Portfolio Management',
    'version': '20.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': 'Manage bank checkbooks with serial ranges, check leaves, '
               'inbound/outbound check portfolios, and check lifecycle accounting',
    'description': """
COA Checkbook & Check Portfolio Management
==========================================
Designed for businesses operating heavily with post-dated and bank checks:

- **Checkbooks**: Define bank checkbooks with serial ranges (e.g. 1001 to 1050) and track every leaf status.
- **Inbound Check Portfolios (حافظة قبض)**: Receive customer checks into portfolio, send under collection, collect or mark bounced.
- **Outbound Check Portfolios (حافظة صرف)**: Issue supplier checks from checkbook serial leaves, track delivery and bank clearing.
- **Accounting Integration**: Automated journal entries for Notes Receivable / Notes Payable and Bank clearing.
    """,
    'author': 'Community of Accounts (COA)',
    'website': 'https://www.communityofaccounts.com',
    'depends': ['account', 'analytic', 'mail'],
    'data': [
        'security/ir.access.csv',
        'data/check_sequence.xml',
        'views/checkbook_views.xml',
        'views/check_views.xml',
        'views/check_portfolio_views.xml',
        'views/check_menus.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}

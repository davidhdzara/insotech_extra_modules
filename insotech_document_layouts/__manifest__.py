# -*- coding: utf-8 -*-
{
    'name': 'InSoTech Premium Document Layouts',
    'version': '19.0.1.0.0',
    'category': 'Technical',
    'summary': 'Professional PDF Document Layouts for InSoTech aligning with Brand Manual v2.0',
    'author': 'InSoTech',
    'website': 'https://www.insotech.it',
    'depends': ['web'],
    'data': [
        'views/report_templates.xml',
        'data/report_layout.xml',
    ],
    'assets': {
        'web.report_assets_common': [
            'insotech_document_layouts/static/src/scss/layout_insotech.scss',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'auto_install': False,
}

# -*- coding: utf-8 -*-
"""Unlock the settings view before data reload.

A stored/noupdate copy of the Card Decks Images settings view
would hide the new repo-size alert fields after upgrade (same
failure seen with the featured carousel settings). Clearing ir_model_data.noupdate (ir_ui_view has no such column)
on exactly that view lets the upgrade write the current
arch. Idempotent; touches nothing else.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute(
        """
        UPDATE ir_model_data
           SET noupdate = FALSE
         WHERE module = 'carddecks_images'
           AND name = 'res_config_settings_view_form_carddecks_images'
           AND model = 'ir.ui.view'
           AND COALESCE(noupdate, FALSE) IS TRUE
        """)
    if cr.rowcount:
        _logger.info(
            'carddecks_images 16.0.1.1.0: unlocked settings view')

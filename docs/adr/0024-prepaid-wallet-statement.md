# ADR 0024 · Monthly prepaid wallet statement

The family portal shows itemized wallet purchases for one BS month. It accepts an optional ISO AD date to select the month and defaults to the current Nepal date. The statement uses the posted journal date. It includes shop, item, quantity, unit price, line total and the month total. Amounts are serialized as decimal strings in integer paisa.

The statement is available at `/api/v1/school/portal/children/<student-id>/wallet/statement/` and CSV at its `export/` child route. Both require the family portal grant, a linked or self student, and an enabled wallet. Both reads are audited. Prepaid purchases already posted at checkout appear for information and do not create a separate fee charge.

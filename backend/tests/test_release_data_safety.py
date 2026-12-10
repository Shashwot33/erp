import pytest
from django.db import connection


@pytest.mark.django_db
def test_recent_school_tables_enforce_postgresql_rls() -> None:
    tables = [
        "events_outboxevent",
        "school_homework_submission",
        "school_wallet_wallet",
        "school_wallet_walletcard",
        "school_wallet_wallettransaction",
        "school_wallet_walletcreditbill",
        "school_wallet_walletcreditbillpurchase",
        "school_wallet_walletcreditcheckout",
        "school_shop_shop",
        "school_shop_product",
        "school_shop_purchase",
        "school_shop_purchaseline",
        "school_transport_bus",
        "school_transport_rider",
        "school_transport_riderproposal",
        "school_transport_trip",
        "school_cctv_camera",
        "school_gate_biometricconsent",
        "school_gate_gatescan",
        "school_exams_questiondraft",
    ]
    immutable = [
        "school_wallet_wallettransaction",
        "school_shop_purchase",
        "school_shop_purchaseline",
        "school_gate_gatescan",
    ]
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT cls.relname, cls.relrowsecurity, cls.relforcerowsecurity
            FROM pg_class cls JOIN pg_namespace ns ON ns.oid = cls.relnamespace
            WHERE ns.nspname = current_schema() AND cls.relname = ANY(%s)
            """,
            [tables],
        )
        assert set(cursor.fetchall()) == {(table, True, True) for table in tables}
        cursor.execute(
            """
            SELECT tablename, cmd FROM pg_policies
            WHERE schemaname = current_schema() AND tablename = ANY(%s)
            """,
            [immutable],
        )
        assert set(cursor.fetchall()) == {
            (table, operation) for table in immutable for operation in ("SELECT", "INSERT")
        }
        cursor.execute(
            """
            SELECT cls.relname
            FROM pg_trigger trg JOIN pg_class cls ON cls.oid = trg.tgrelid
            JOIN pg_namespace ns ON ns.oid = cls.relnamespace
            WHERE ns.nspname = current_schema() AND cls.relname = ANY(%s)
                AND NOT trg.tgisinternal AND trg.tgenabled IN ('O', 'A')
                AND trg.tgfoid = 'finance_prevent_ledger_mutation()'::regprocedure
            """,
            [immutable],
        )
        assert {row[0] for row in cursor.fetchall()} == set(immutable)
